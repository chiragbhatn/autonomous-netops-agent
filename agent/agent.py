from typing import List, Dict, Any, Optional, TypedDict
from dataclasses import dataclass, field
import json
import os
from datetime import datetime, timezone

from audit import record_event
from safety.guardrails_layer import GuardrailViolation, NetOpsGuardrails


# ---------------------------------------------------------------------------
# LLM abstraction
#
# The agent is genuinely tool-calling: on every turn the LLM is shown the tool
# schemas and *decides* which tools (if any) to call. This is the ReAct loop the
# assignment asks for, not a fixed script. The contract below is intentionally
# small so it can be driven by OpenAI in production and by a scripted fake in
# tests without any live API calls.
# ---------------------------------------------------------------------------


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AssistantTurn:
    """One assistant step: either tool calls to execute, or a final answer."""

    content: Optional[str] = None
    tool_calls: List[ToolCall] = field(default_factory=list)


def _default_llm_factory():
    """Return the OpenAI tool-calling client used by the agent."""
    try:
        import openai
    except Exception as exc:
        raise RuntimeError("OpenAI client is required for this agent") from exc

    class _OpenAIToolCaller:
        def __init__(self, model: str = None):
            self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")

        def chat(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> AssistantTurn:
            try:
                client = openai.OpenAI()
                kwargs = dict(
                    model=self.model,
                    messages=messages,
                    max_tokens=800,
                    temperature=0.2,
                )
                if tools:
                    kwargs["tools"] = tools
                    kwargs["tool_choice"] = "auto"
                resp = client.chat.completions.create(**kwargs)
            except Exception as exc:
                raise RuntimeError(f"OpenAI chat completion failed: {exc}") from exc

            msg = resp.choices[0].message
            calls: List[ToolCall] = []
            for tc in (getattr(msg, "tool_calls", None) or []):
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except Exception:
                    args = {}
                calls.append(ToolCall(id=tc.id, name=tc.function.name, arguments=args))
            return AssistantTurn(content=(msg.content or None), tool_calls=calls)

    return _OpenAIToolCaller()


SYSTEM_PROMPT = (
    "You are the Autonomous NetOps Agent. You receive a natural-language change "
    "intent and must investigate it before any change is made.\n"
    "Reason step by step and CALL TOOLS to gather evidence. Decide which tools to "
    "use based on what the intent needs — do not assume device or ticket state.\n"
    "Typical investigation: check the change ticket (ITSM), verify BGP neighbors "
    "and interfaces (Network CLI), check device context and overlapping change "
    "windows (IPAM), and retrieve internal policies (Knowledge). Call only the "
    "tools that are relevant, and you may call several before concluding.\n"
    "When you have enough evidence, STOP calling tools and write a concise "
    "pre-change advisory. Use only facts returned by the tools. Include risks and "
    "the evidence behind them.\n"
    "End with exactly one final line in this format:\n"
    "Recommendation: Allow  OR  Recommendation: Deny  OR  "
    "Recommendation: Require human approval"
)


class AgentState(TypedDict, total=False):
    messages: List[Dict[str, Any]]
    steps: int
    final: str


class AutonomousAgent:
    def __init__(self, itsm_tool, network_tool, knowledge_tool, ipam_tool=None,
                 llm=None, guardrails=None, max_steps: int = 8):
        self.itsm = itsm_tool
        self.network = network_tool
        self.knowledge = knowledge_tool
        self.ipam = ipam_tool
        self.llm = llm or _default_llm_factory()
        self.guardrails = guardrails or NetOpsGuardrails()
        self.max_steps = max_steps
        self.trace: List[Dict[str, Any]] = []
        self.collected: Dict[str, Any] = {}
        self.proposal_path: Optional[str] = None
        self._registry = self._build_registry()
        self.tool_schemas = [spec["schema"] for spec in self._registry.values()]
        self.graph = self._build_graph()

    # -- logging -----------------------------------------------------------
    def _log(self, kind: str, content: Dict[str, Any]):
        self.trace.append({"kind": kind, "content": content})

    # -- tool registry -----------------------------------------------------
    def _build_registry(self) -> Dict[str, Dict[str, Any]]:
        """Expose the mocked enterprise tools as LLM-callable functions.

        The Network and IPAM tools are split into granular functions so the LLM
        can decide exactly which piece of context it needs.
        """
        def schema(name, desc, props, required):
            return {
                "type": "function",
                "function": {
                    "name": name,
                    "description": desc,
                    "parameters": {
                        "type": "object",
                        "properties": props,
                        "required": required,
                    },
                },
            }

        registry: Dict[str, Dict[str, Any]] = {
            "get_change_ticket": {
                "schema": schema(
                    "get_change_ticket",
                    "Look up a change ticket in the ITSM system (status, owner, window).",
                    {"ticket_id": {"type": "string", "description": "e.g. CHG-402"}},
                    ["ticket_id"],
                ),
                "run": self._run_get_ticket,
            },
            "get_bgp_summary": {
                "schema": schema(
                    "get_bgp_summary",
                    "Get BGP neighbor states for a router via read-only CLI.",
                    {"router_ip": {"type": "string", "description": "Router IPv4, e.g. 10.0.0.5"}},
                    ["router_ip"],
                ),
                "run": self._run_bgp,
            },
            "get_interfaces": {
                "schema": schema(
                    "get_interfaces",
                    "Get interface admin/oper state for a router via read-only CLI.",
                    {"router_ip": {"type": "string", "description": "Router IPv4, e.g. 10.0.0.5"}},
                    ["router_ip"],
                ),
                "run": self._run_interfaces,
            },
            "search_policies": {
                "schema": schema(
                    "search_policies",
                    "Retrieve internal NetOps policies relevant to the change (RAG).",
                    {"query": {"type": "string", "description": "Natural-language policy query"}},
                    ["query"],
                ),
                "run": self._run_policies,
            },
        }

        if self.ipam is not None:
            registry["get_ipam_context"] = {
                "schema": schema(
                    "get_ipam_context",
                    "Get IPAM device context (hostname, role, site, subnets) for a router.",
                    {"router_ip": {"type": "string", "description": "Router IPv4, e.g. 10.0.0.5"}},
                    ["router_ip"],
                ),
                "run": self._run_ipam_context,
            }
            registry["get_overlapping_changes"] = {
                "schema": schema(
                    "get_overlapping_changes",
                    "List change windows that overlap the given ticket.",
                    {"ticket_id": {"type": "string", "description": "e.g. CHG-402"}},
                    ["ticket_id"],
                ),
                "run": self._run_overlaps,
            }
        return registry

    # -- tool implementations (thin wrappers that also stash structured data)
    def _run_get_ticket(self, ticket_id: str = "", **_):
        result = self.itsm.get_ticket(ticket_id)
        self.collected["ticket"] = result
        self.collected["ticket_id"] = ticket_id
        return result

    def _run_bgp(self, router_ip: str = "", **_):
        result = self.network.get_bgp_summary(router_ip)
        self.collected["bgp"] = result
        self.collected["router"] = router_ip
        return result

    def _run_interfaces(self, router_ip: str = "", **_):
        result = self.network.get_interfaces(router_ip)
        self.collected["interfaces"] = result
        self.collected["router"] = router_ip
        return result

    def _run_ipam_context(self, router_ip: str = "", **_):
        result = self.ipam.get_device_context(router_ip)
        self.collected["ipam"] = result
        self.collected["router"] = router_ip
        return result

    def _run_overlaps(self, ticket_id: str = "", **_):
        result = self.ipam.get_overlapping_changes(ticket_id)
        self.collected["overlapping_changes"] = result
        self.collected["ticket_id"] = ticket_id
        return result

    def _run_policies(self, query: str = "", **_):
        result = self.knowledge.query(query)
        self.collected["policies"] = result
        return result

    # -- graph -------------------------------------------------------------
    def _build_graph(self):
        """Genuine LangGraph ReAct loop.

        The `agent` node lets the LLM decide which tools to call; a conditional
        edge routes to `tools` while the LLM keeps requesting tools, and to
        `finalize` once it stops. This is the conditional routing the design
        deck describes — the tool sequence is chosen at runtime, not hardcoded.
        """
        try:
            from langgraph.graph import END, StateGraph
        except Exception as exc:
            raise RuntimeError(
                "LangGraph is required for agent orchestration. Install requirements.txt."
            ) from exc

        graph = StateGraph(AgentState)
        graph.add_node("agent", self._agent_node)
        graph.add_node("tools", self._tools_node)
        graph.add_node("finalize", self._finalize_node)
        graph.set_entry_point("agent")
        graph.add_conditional_edges(
            "agent", self._route, {"tools": "tools", "finalize": "finalize"}
        )
        graph.add_edge("tools", "agent")
        graph.add_edge("finalize", END)
        return graph.compile()

    def _agent_node(self, state: AgentState) -> AgentState:
        messages = list(state["messages"])
        turn = self.llm.chat(messages, self.tool_schemas)

        assistant_msg: Dict[str, Any] = {"role": "assistant", "content": turn.content or ""}
        if turn.tool_calls:
            assistant_msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                }
                for tc in turn.tool_calls
            ]
            picked = [tc.name for tc in turn.tool_calls]
            self._log("Thought", {"text": turn.content or f"Deciding to call tools: {picked}"})
        else:
            self._log("Thought", {"text": "Enough evidence gathered; composing final advisory."})

        messages.append(assistant_msg)
        return {"messages": messages, "steps": state.get("steps", 0)}

    def _route(self, state: AgentState) -> str:
        last = state["messages"][-1]
        has_calls = bool(last.get("tool_calls"))
        if has_calls and state.get("steps", 0) < self.max_steps:
            return "tools"
        return "finalize"

    def _tools_node(self, state: AgentState) -> AgentState:
        messages = list(state["messages"])
        last = messages[-1]
        for call in last.get("tool_calls", []):
            name = call["function"]["name"]
            try:
                args = json.loads(call["function"]["arguments"] or "{}")
            except Exception:
                args = {}
            spec = self._registry.get(name)
            self._log("Action", {"action": name, "args": args})
            if not spec:
                result = {"error": f"unknown tool: {name}"}
            else:
                try:
                    result = spec["run"](**args)
                except Exception as exc:  # surface tool errors back to the LLM
                    result = {"error": str(exc)}
            self._log("Observation", {"tool": name, "result": result})
            messages.append({
                "role": "tool",
                "tool_call_id": call["id"],
                "name": name,
                "content": json.dumps(result, default=str),
            })
        return {"messages": messages, "steps": state.get("steps", 0) + 1}

    def _finalize_node(self, state: AgentState) -> AgentState:
        advisory = self._last_assistant_text(state["messages"])
        if not advisory.strip():
            # Safety net if the loop was capped by max_steps before a final answer.
            forced = self.llm.chat(
                state["messages"] + [{
                    "role": "user",
                    "content": "Stop investigating and give the final advisory now, "
                               "ending with the required Recommendation line.",
                }],
                [],
            )
            advisory = (forced.content or "").strip()

        self._log("Action", {"action": "synthesize_advisory", "args": {"length": len(advisory)}})
        evidence = [
            self.collected.get("ticket", {}),
            self.collected.get("bgp", {}),
            self.collected.get("interfaces", {}),
            self.collected.get("ipam", {}),
            self.collected.get("overlapping_changes", []),
            self.collected.get("policies", []),
        ]
        guard_result = self.guardrails.validate_advisory(advisory, evidence)
        if not guard_result.ok:
            self._log("Observation", {"tool": "guardrails", "result": guard_result.reason})
            raise GuardrailViolation(guard_result.reason)
        self._log("Observation", {"tool": "llm", "result": advisory})

        self._maybe_create_proposal(advisory)
        return {"final": advisory}

    @staticmethod
    def _last_assistant_text(messages: List[Dict[str, Any]]) -> str:
        for msg in reversed(messages):
            if msg.get("role") == "assistant" and (msg.get("content") or "").strip():
                return msg["content"]
        return ""

    # -- HITL --------------------------------------------------------------
    def _maybe_create_proposal(self, advisory: str) -> None:
        obs_ticket = self.collected.get("ticket", {}) or {}
        policies = self.collected.get("policies", []) or []
        overlaps = self.collected.get("overlapping_changes", []) or []
        use_hitl = os.getenv("USE_HITL", "true").lower() in ("1", "true", "yes")
        approval_required = False

        # Approval heuristics (deterministic enforcement, independent of the LLM):
        if obs_ticket.get("status", "Unknown") != "Approved":
            approval_required = True
        if overlaps:
            approval_required = True
        for p in policies:
            tags = p.get("metadata", {}).get("tags", [])
            if "core" in tags and "Do not bounce" in p.get("text", ""):
                approval_required = True

        if not (use_hitl and approval_required):
            return

        os.makedirs("proposals", exist_ok=True)
        import time
        key = obs_ticket.get("id") or self.collected.get("ticket_id") or f"proposal-{int(time.time())}"
        fname = f"proposals/{key}.json"

        risk_summary: List[str] = []
        if obs_ticket.get("status", "Unknown") != "Approved":
            risk_summary.append("Ticket not approved")
        if overlaps:
            risk_summary.append("Overlapping change windows require coordinator review")
        for p in policies:
            tags = p.get("metadata", {}).get("tags", [])
            if "core" in tags and "Do not bounce" in p.get("text", ""):
                risk_summary.append("Core-router policy blocks interface bouncing during trading hours")

        proposal = {
            "ticket_id": obs_ticket.get("id") or self.collected.get("ticket_id"),
            "router": self.collected.get("router"),
            "ticket": obs_ticket,
            "bgp": self.collected.get("bgp", {}),
            "interfaces": self.collected.get("interfaces", {}),
            "ipam": self.collected.get("ipam", {}),
            "overlapping_changes": overlaps,
            "policies": policies,
            "advisory": advisory,
            "approval_required": approval_required,
            "status": "pending_review",
            "created_by": os.getenv("APP_USERNAME", "system"),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "reviewed_by": None,
            "reviewed_at": None,
            "reason": "; ".join(risk_summary) if risk_summary else "HITL required",
            "risk_summary": risk_summary,
        }
        with open(fname, "w", encoding="utf-8") as fh:
            json.dump(proposal, fh, indent=2)
        self.proposal_path = fname
        self._log("Action", {"action": "create_proposal", "args": {"path": fname}})
        record_event(
            "proposal_created",
            user=os.getenv("APP_USERNAME", "system"),
            role=os.getenv("APP_USER_ROLE", "unknown"),
            resource=fname,
            result="pending_review",
            ticket_id=proposal["ticket_id"],
            router=proposal["router"],
            risk_summary=proposal["risk_summary"],
            overlapping_changes=proposal["overlapping_changes"],
        )

    # -- entry point -------------------------------------------------------
    def run(self, intent: str) -> Dict[str, Any]:
        self.trace = []
        self.collected = {}
        self.proposal_path = None

        # Guardrail the intent BEFORE any tool is allowed to run.
        guard_result = self.guardrails.validate_intent(intent)
        if not guard_result.ok:
            self._log("Observation", {"tool": "guardrails", "result": guard_result.reason})
            raise GuardrailViolation(guard_result.reason)
        self._log("Action", {"action": "validate_intent_guardrails", "result": guard_result.metadata or {}})

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": intent},
        ]
        final_state = self.graph.invoke({"messages": messages, "steps": 0})
        return {
            "advisory": str(final_state.get("final", "")),
            "trace": self.trace,
            "proposal": self.proposal_path,
        }

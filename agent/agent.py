from typing import List, Dict, Any, Optional, TypedDict
import re
import os
from datetime import datetime, timezone

from audit import record_event
from safety.guardrails_layer import GuardrailViolation, NetOpsGuardrails


def _default_llm_factory():
    """Return the OpenAI/ChatGPT client used by the agent.
    """
    try:
        import openai
    except Exception as exc:
        raise RuntimeError("OpenAI client is required for this agent") from exc

    class _OpenAIOnly:
        def __init__(self, model: str = None):
            self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")

        def _extract_content(self, resp):
            try:
                return resp["choices"][0]["message"]["content"].strip()
            except Exception:
                pass
            try:
                return resp.choices[0].message.content.strip()
            except Exception:
                pass
            return str(resp)

        def __call__(self, prompt: str) -> str:
            try:
                client = openai.OpenAI()
                resp = client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=512,
                    temperature=0.2,
                )
                return self._extract_content(resp)
            except Exception as exc:
                raise RuntimeError(f"OpenAI chat completion failed: {exc}") from exc

    return _OpenAIOnly()


class AutonomousAgent:
    def __init__(self, itsm_tool, network_tool, knowledge_tool, ipam_tool=None, llm=None, guardrails=None):
        self.itsm = itsm_tool
        self.network = network_tool
        self.knowledge = knowledge_tool
        self.ipam = ipam_tool
        self.llm = llm or _default_llm_factory()
        self.guardrails = guardrails or NetOpsGuardrails()
        self.trace: List[Dict[str, Any]] = []
        self.graph = self._build_graph()

    def _log(self, kind: str, content: Dict[str, Any]):
        self.trace.append({"kind": kind, "content": content})

    def _parse_intent(self, intent: str) -> Dict[str, Any]:
        ticket = None
        router = None
        m = re.search(r"(CHG-\d+)", intent, re.IGNORECASE)
        if m:
            ticket = m.group(1).upper()
        m2 = re.search(r"(\d+\.\d+\.\d+\.\d+)", intent)
        if m2:
            router = m2.group(1)
        return {"ticket": ticket, "router": router}

    def _build_graph(self):
        """Build the agent orchestration graph.

        Runtime uses LangGraph so the agent flow is explicit and inspectable.
        """
        nodes = [
            ("parse_intent", self._node_parse_intent),
            ("query_itsm", self._node_query_itsm),
            ("query_network", self._node_query_network),
            ("query_ipam", self._node_query_ipam),
            ("query_knowledge", self._node_query_knowledge),
            ("synthesize_advisory", self._node_synthesize_advisory),
            ("maybe_create_proposal", self._node_maybe_create_proposal),
        ]

        try:
            from langgraph.graph import END, StateGraph
        except Exception as exc:
            raise RuntimeError("LangGraph is required for agent orchestration. Install requirements.txt.") from exc

        graph = StateGraph(AgentState)
        for name, node in nodes:
            graph.add_node(name, node)
        graph.set_entry_point("parse_intent")
        graph.add_edge("parse_intent", "query_itsm")
        graph.add_edge("query_itsm", "query_network")
        graph.add_edge("query_network", "query_ipam")
        graph.add_edge("query_ipam", "query_knowledge")
        graph.add_edge("query_knowledge", "synthesize_advisory")
        graph.add_edge("synthesize_advisory", "maybe_create_proposal")
        graph.add_edge("maybe_create_proposal", END)
        return graph.compile()

    def _node_parse_intent(self, state: "AgentState") -> "AgentState":
        intent = state["intent"]
        guard_result = self.guardrails.validate_intent(intent)
        if not guard_result.ok:
            self._log("Observation", {"tool": "guardrails", "result": guard_result.reason})
            raise GuardrailViolation(guard_result.reason)
        self._log("Action", {"action": "validate_intent_guardrails", "result": guard_result.metadata or {}})

        thought = {"text": f"Received intent: {intent}. Parse intent."}
        self._log("Thought", thought)

        parsed = self._parse_intent(intent)
        self._log("Action", {"action": "parse_intent", "result": parsed})
        return {**state, "parsed": parsed}

    def _node_query_itsm(self, state: "AgentState") -> "AgentState":
        parsed = state["parsed"]
        if parsed.get("ticket"):
            self._log("Thought", {"text": f"Ticket {parsed['ticket']} found; will query ITSM."})
            obs_ticket = self.itsm.get_ticket(parsed["ticket"])
            self._log("Action", {"action": "call_itsm", "args": {"ticket": parsed["ticket"]}})
            self._log("Observation", {"tool": "itsm", "result": obs_ticket})
        else:
            obs_ticket = {"status": "Unknown"}
        return {**state, "ticket": obs_ticket}

    def _node_query_network(self, state: "AgentState") -> "AgentState":
        parsed = state["parsed"]
        if parsed.get("router"):
            self._log("Thought", {"text": f"Router {parsed['router']} found; will query network CLI for BGP and interfaces."})
            bgp = self.network.get_bgp_summary(parsed["router"])
            self._log("Action", {"action": "call_network_bgp", "args": {"router": parsed["router"]}})
            self._log("Observation", {"tool": "network_bgp", "result": bgp})
            intfs = self.network.get_interfaces(parsed["router"])
            self._log("Action", {"action": "call_network_interfaces", "args": {"router": parsed["router"]}})
            self._log("Observation", {"tool": "network_interfaces", "result": intfs})
        else:
            bgp = {}
            intfs = {}
        return {**state, "bgp": bgp, "interfaces": intfs}

    def _node_query_ipam(self, state: "AgentState") -> "AgentState":
        if not self.ipam:
            return {**state, "ipam": {}, "overlapping_changes": []}

        parsed = state["parsed"]
        router = parsed.get("router")
        ticket = parsed.get("ticket")
        self._log("Thought", {"text": "Querying IPAM and change calendar for device context and overlaps."})

        ipam_context = self.ipam.get_device_context(router) if router else {}
        overlaps = self.ipam.get_overlapping_changes(ticket) if ticket else []
        self._log("Action", {"action": "call_ipam", "args": {"router": router, "ticket": ticket}})
        self._log("Observation", {"tool": "ipam", "result": {"device": ipam_context, "overlapping_changes": overlaps}})
        return {**state, "ipam": ipam_context, "overlapping_changes": overlaps}

    def _node_query_knowledge(self, state: "AgentState") -> "AgentState":
        query_text = state["intent"]
        self._log("Thought", {"text": "Querying knowledge base for relevant policies."})
        policies = self.knowledge.query(query_text)
        self._log("Action", {"action": "call_knowledge", "args": {"query": query_text}})
        self._log("Observation", {"tool": "knowledge", "result": policies})
        return {**state, "policies": policies}

    def _node_synthesize_advisory(self, state: "AgentState") -> "AgentState":
        prompt_parts = [
            "You are a NetOps advisory assistant. Produce a concise pre-change advisory.",
            "Use only the supplied tool observations. Do not invent device state.",
            "Recommend human approval for unsafe, unapproved, or policy-blocked changes.",
            f"Intent: {state['intent']}",
            f"Ticket info: {state['ticket']}",
            f"BGP summary: {state['bgp']}",
            f"Interfaces: {state['interfaces']}",
            f"IPAM/device context: {state.get('ipam', {})}",
            f"Overlapping changes: {state.get('overlapping_changes', [])}",
            f"Policies: {state['policies']}",
            "Include concise risks and evidence.",
            "End with exactly one final line in this format: Recommendation: Allow, Recommendation: Deny, or Recommendation: Require human approval.",
        ]
        prompt = "\n\n".join(prompt_parts)
        self._log("Thought", {"text": "Synthesizing final advisory with LLM."})
        self._log("Action", {"action": "call_llm", "args": {"prompt_length": len(prompt)}})
        advisory = self.llm(prompt)
        advisory_text = str(advisory)
        evidence = [
            state["ticket"],
            state["bgp"],
            state["interfaces"],
            state.get("ipam", {}),
            state.get("overlapping_changes", []),
            state["policies"],
        ]
        guard_result = self.guardrails.validate_advisory(advisory_text, evidence)
        if not guard_result.ok:
            self._log("Observation", {"tool": "guardrails", "result": guard_result.reason})
            raise GuardrailViolation(guard_result.reason)
        self._log("Action", {"action": "validate_advisory_guardrails", "result": guard_result.metadata or {}})
        self._log("Observation", {"tool": "llm", "result": advisory_text})
        return {**state, "advisory": advisory_text}

    def _node_maybe_create_proposal(self, state: "AgentState") -> "AgentState":
        parsed = state["parsed"]
        obs_ticket = state["ticket"]
        policies = state["policies"]
        overlaps = state.get("overlapping_changes", [])
        use_hitl = os.getenv("USE_HITL", "true").lower() in ("1", "true", "yes")
        proposal_path = None
        approval_required = False

        # Simple approval heuristics:
        # - If ticket is not Approved -> require approval
        # - If any retrieved policy contains the tag 'core' and mentions 'Do not bounce' -> require approval
        if obs_ticket.get("status", "Unknown") != "Approved":
            approval_required = True
        if overlaps:
            approval_required = True

        for p in policies:
            tags = p.get("metadata", {}).get("tags", [])
            txt = p.get("text", "")
            if "core" in tags and "Do not bounce" in txt:
                approval_required = True

        if use_hitl and approval_required:
            # create proposals dir and save a proposal JSON for human review
            import json, time
            os.makedirs("proposals", exist_ok=True)
            key = obs_ticket.get("id") or f"proposal-{int(time.time())}"
            fname = f"proposals/{key}.json"
            risk_summary = []
            if obs_ticket.get("status", "Unknown") != "Approved":
                risk_summary.append("Ticket not approved")
            if overlaps:
                risk_summary.append("Overlapping change windows require coordinator review")
            for p in policies:
                tags = p.get("metadata", {}).get("tags", [])
                if "core" in tags and "Do not bounce" in p.get("text", ""):
                    risk_summary.append("Core-router policy blocks interface bouncing during trading hours")
            proposal = {
                "ticket_id": obs_ticket.get("id"),
                "router": parsed.get("router"),
                "ticket": obs_ticket,
                "bgp": state["bgp"],
                "interfaces": state["interfaces"],
                "ipam": state.get("ipam", {}),
                "overlapping_changes": overlaps,
                "policies": policies,
                "advisory": state["advisory"],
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
            proposal_path = fname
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

        return {**state, "proposal": proposal_path, "approval_required": approval_required}

    def run(self, intent: str) -> Dict[str, Any]:
        self.trace = []
        final_state = self.graph.invoke({"intent": intent})
        return {
            "advisory": str(final_state.get("advisory", "")),
            "trace": self.trace,
            "proposal": final_state.get("proposal"),
        }


class AgentState(TypedDict, total=False):
    intent: str
    parsed: Dict[str, Optional[str]]
    ticket: Dict[str, Any]
    bgp: Dict[str, Any]
    interfaces: Dict[str, Any]
    policies: List[Dict[str, Any]]
    ipam: Dict[str, Any]
    overlapping_changes: List[Dict[str, Any]]
    advisory: str
    proposal: Optional[str]
    approval_required: bool

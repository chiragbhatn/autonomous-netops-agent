import json
import os
import sys
from pathlib import Path

import examples.run_scenario as run_scenario
import agent.agent as agent_module
from agent.agent import AssistantTurn, ToolCall


class FakeLLM:
    """Tool-calling fake: investigates via tools, then concludes."""

    def chat(self, messages, tools):
        if any(m.get("role") == "tool" for m in messages):
            return AssistantTurn(
                content=(
                    "Pre-Change Advisory: overlapping change window and core "
                    "policy on interface bounce identified for CHG-402 on "
                    "router 10.0.0.5 (BGP reviewed).\n"
                    "Recommendation: Require human approval."
                )
            )
        return AssistantTurn(
            content="Investigating ticket, BGP, IPAM and policies.",
            tool_calls=[
                ToolCall("c1", "get_change_ticket", {"ticket_id": "CHG-402"}),
                ToolCall("c2", "get_bgp_summary", {"router_ip": "10.0.0.5"}),
                ToolCall("c3", "get_ipam_context", {"router_ip": "10.0.0.5"}),
                ToolCall("c4", "get_overlapping_changes", {"ticket_id": "CHG-402"}),
                ToolCall("c5", "search_policies", {"query": "drain router 10.0.0.5"}),
            ],
        )


class FakeKnowledgeTool:
    def query(self, query_text: str, top_k: int = 3):
        return [
            {
                "text": "Do not bounce interfaces on core routers during trading hours.",
                "metadata": {"id": "policy-1", "tags": ["trading-hours", "core"]},
                "score": 0.9,
            }
        ]


def test_runner_creates_trace_and_proposal(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ADMIN_USERNAME", "chirag")
    monkeypatch.setenv("CHIRAG_API_KEY", "chirag-admin-token")
    monkeypatch.setattr(agent_module, "_default_llm_factory", lambda: FakeLLM())
    monkeypatch.setattr("tools.knowledge.KnowledgeRetrievalTool", lambda: FakeKnowledgeTool())

    argv = [
        "run_scenario.py",
        "--user",
        "chirag",
        "--api-key",
        "chirag-admin-token",
        "--intent",
        "Drain router 10.0.0.5 for ticket CHG-402",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    run_scenario.main()

    trace_file = tmp_path / "trace.json"
    assert trace_file.exists()
    trace = json.loads(trace_file.read_text(encoding="utf-8"))
    assert trace

    proposals = list((tmp_path / "proposals").glob("*.json"))
    assert proposals

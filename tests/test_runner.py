import json
import os
import sys
from pathlib import Path

import examples.run_scenario as run_scenario
import agent.agent as agent_module


class FakeLLM:
    def __call__(self, prompt: str) -> str:
        return (
            "Pre-Change Advisory:\n\n"
            "Recommendation: Require human approval.\n"
            "Risks: operational impact and policy review required."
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

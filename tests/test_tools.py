from tools.knowledge import KnowledgeRetrievalTool
import pytest

from tools.ipam import IPAMQueryTool
from tools.itsm import ITSMQueryTool
from tools.network_cli import NetworkCLITool, validate_read_only_command


def test_network_mock_bgp_summary():
    tool = NetworkCLITool()
    result = tool.get_bgp_summary("10.0.0.5")
    assert result["router"] == "10.0.0.5"
    assert result["bgp_summary"]


def test_network_mock_interfaces():
    tool = NetworkCLITool()
    result = tool.get_interfaces("10.0.0.5")
    assert result["router"] == "10.0.0.5"
    assert result["interfaces"]


def test_network_inventory_has_multiple_mock_routers():
    tool = NetworkCLITool()
    for router in ("10.0.0.5", "10.0.0.6", "10.0.1.1", "10.0.2.1"):
        bgp = tool.get_bgp_summary(router)
        interfaces = tool.get_interfaces(router)

        assert bgp["router"] == router
        assert bgp["bgp_summary"]
        assert interfaces["interfaces"]


def test_itsm_and_ipam_include_additional_network_scenarios():
    itsm = ITSMQueryTool()
    ipam = IPAMQueryTool()

    assert itsm.get_ticket("CHG-1201")["status"] == "Approved"
    assert ipam.get_device_context("10.0.0.6")["hostname"] == "edge-router-03"
    assert ipam.get_device_context("10.0.1.1")["role"] == "core"
    assert ipam.get_device_context("10.0.2.1")["site"] == "DEL-DC1"
    assert ipam.get_overlapping_changes("CHG-3309")


def test_network_command_guardrails_allow_only_safe_show_commands():
    assert validate_read_only_command(" show   ip bgp   summary ") == "show ip bgp summary"

    with pytest.raises(PermissionError):
        validate_read_only_command("clear ip bgp *")

    with pytest.raises(PermissionError):
        validate_read_only_command("configure terminal")


def test_knowledge_openai_backend(monkeypatch):
    class FakeEmbeddings:
        pass

    class FakeIndex:
        def similarity_search_with_relevance_scores(self, query_text, k=3):
            from types import SimpleNamespace

            return [
                (SimpleNamespace(page_content="Do not bounce interfaces on core routers during trading hours.", metadata={"id": "policy-1", "tags": ["trading-hours", "core"]}), 0.97)
            ]

    tool = KnowledgeRetrievalTool(
        embeddings=FakeEmbeddings(),
        index_factory=lambda docs, embeddings: FakeIndex(),
    )
    results = tool.query("drain router policy")
    assert results
    assert isinstance(results[0]["text"], str)
    assert "score" in results[0]

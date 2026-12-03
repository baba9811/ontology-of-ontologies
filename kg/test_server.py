import time

import pytest
from mcp import Client

from kg.server import mcp

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def vault_root(rich_vault, monkeypatch):
    monkeypatch.setenv("KG_ROOT", str(rich_vault))
    return rich_vault


async def test_lists_seven_tools_with_annotations():
    async with Client(mcp) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert set(tools) == {"schema", "find", "describe", "query", "examples", "graph", "write"}
    hints = tools["write"].annotations
    assert (hints.read_only_hint, hints.destructive_hint, hints.idempotent_hint, hints.open_world_hint) == (
        False, True, False, False)
    for name in set(tools) - {"write"}:
        assert tools[name].annotations.read_only_hint is True
        assert tools[name].annotations.open_world_hint is False


async def test_write_tool_dry_run_and_refusal(vault_root):
    change = {"note": "w3c", "set": {"label": "World Wide Web Consortium"}, "source": "[[src]]"}
    async with Client(mcp) as client:
        preview = await client.call_tool("write", {"changes": [change], "dry_run": True})
        assert preview.structured_content["updated"] == ["entities/w3c.md"]
        assert "+label:" in preview.structured_content["diff"]
        refused = await client.call_tool("write", {"changes": [{"note": "w3c", "set": {"label": "x"}}]})
    assert refused.is_error
    assert "need source" in refused.content[0].text


async def test_tools_return_structured_content():
    async with Client(mcp) as client:
        found = await client.call_tool("find", {"text": "sparql"})
        assert found.structured_content["matches"][0]["iri"] == "kb:sparql"
        overview = await client.call_tool("schema", {})
        assert "classes" in overview.structured_content
        detail = await client.call_tool("describe", {"ref": "kb:sparql"})
        assert detail.structured_content["iri"] == "kb:sparql"
        answer = await client.call_tool("query", {"sparql": "ASK { ?s a kb:Standard }"})
        assert answer.structured_content["answer"] is True
        listing = await client.call_tool("examples", {})
        assert listing.structured_content["examples"][0]["question"] == "표준은?"
        drawn = await client.call_tool("graph", {"ref": "sparql"})
        assert drawn.structured_content["mermaid"].startswith("flowchart LR")


async def test_errors_are_tool_errors():
    async with Client(mcp) as client:
        update = await client.call_tool("query", {"sparql": "INSERT DATA { kb:a kb:b kb:c }"})
        assert update.is_error
        assert "read-only" in update.content[0].text
        unknown = await client.call_tool("describe", {"ref": "zzz"})
        assert unknown.is_error
        assert "no match" in unknown.content[0].text


async def test_query_timeout_argument():
    cross = "SELECT (COUNT(*) AS ?n) WHERE { ?a ?b ?c . ?d ?e ?f . ?g ?h ?i . ?j ?k ?l . ?m ?n2 ?o }"
    started = time.monotonic()
    async with Client(mcp) as client:
        slow = await client.call_tool("query", {"sparql": cross, "timeout": 0.5})
    assert time.monotonic() - started < 5
    assert slow.is_error
    assert "timed out after 0.5 s" in slow.content[0].text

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


async def test_lists_six_tools():
    async with Client(mcp) as client:
        tools = await client.list_tools()
    assert {tool.name for tool in tools.tools} == {"schema", "find", "describe", "query", "examples", "graph"}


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

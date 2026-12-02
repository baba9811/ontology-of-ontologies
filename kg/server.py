"""Read-only MCP server (stdio) over the vault's knowledge graph. Run: uv run python -m kg.server"""

import os
from pathlib import Path
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from kg import explore
from kg.shapes import validate
from kg.sparql import QUERY_SECONDS, ReadError, run_query
from kg.sparql import examples as list_examples

mcp = MCPServer(
    "ontology-kg",
    instructions=(
        "Answer only from these tools' results and cite the sources describe returns. "
        "Order: schema → find → describe → query; graph draws relations as a Mermaid diagram."
    ),
)


def _root() -> Path:
    # 매 호출마다 읽음 — 테스트·다른 vault 지정용 KG_ROOT, 없으면 작업 디렉터리
    return Path(os.environ.get("KG_ROOT", "."))


def _read(call):
    try:
        return call()
    except ReadError as exc:
        raise ToolError(str(exc)) from None


@mcp.tool()
def schema(class_name: str | None = None) -> dict[str, Any]:
    """Start here. Overview of the knowledge graph: classes, properties (declared and undeclared) with reading direction, reserved keys, example questions. Pass class_name for one class's detail."""
    root = _root()
    return _read(lambda: explore.schema(validate(root), root, class_name))


@mcp.tool()
def find(text: str, type: str | None = None, limit: int = 10) -> dict[str, Any]:
    """Get IRIs by name (label, alias, id or file name), optionally only instances of a class. Use the IRIs it returns; never guess IRIs or predicates."""
    return _read(lambda: explore.find(validate(_root()), text, type, limit))


@mcp.tool()
def describe(ref: str, limit: int = 50) -> dict[str, Any]:
    """Every fact about one node (CURIE, IRI or exact name), outgoing and incoming, with labels and the sources to cite."""
    return _read(lambda: explore.describe(validate(_root()), ref, limit))


@mcp.tool()
def query(sparql: str, limit: int = 100, timeout: float = QUERY_SECONDS) -> dict[str, Any]:
    """Read-only, local-only SPARQL SELECT/ASK/CONSTRUCT. Prefixes kb rdf rdfs owl xsd skos dcterms prov schema need no PREFIX. Project ?x and its rdfs:label. On no rows, recheck schema/find instead of retrying. Graph lookups stop after timeout seconds (default 10); raise it only for a query that must scan a lot."""
    kg = validate(_root())
    return _read(lambda: {**run_query(kg.graph, sparql, limit, timeout), "graph_errors": len(kg.errors)})


@mcp.tool()
def graph(ref: str | None = None, depth: int = 1, limit: int = 60) -> dict[str, Any]:
    """Mermaid flowchart of relations, arcs named by the note key (publishedBy, sources). Pass ref for one node's neighbourhood within depth hops; omit it for every relation. At most 500 arcs (Mermaid's edge cap)."""
    return _read(lambda: explore.graph(validate(_root()), ref, depth, limit))


@mcp.tool()
def examples() -> dict[str, Any]:
    """Validated example questions with their SPARQL, to adapt instead of writing a query from scratch."""
    root = _root()
    return _read(lambda: {"examples": list_examples(root), "graph_errors": len(validate(root).errors)})


if __name__ == "__main__":
    mcp.run()

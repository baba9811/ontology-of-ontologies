"""MCP server (stdio) over the vault's knowledge graph: six reads and one validated write. Run: uv run python -m kg.server"""

import os
from pathlib import Path
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from kg import explore
from kg.shapes import validate
from kg.sparql import QUERY_SECONDS, ReadError, run_query
from kg.sparql import examples as list_examples
from kg.write import Change, WriteError
from kg.write import write as write_changes

mcp = MCPServer(
    "ontology-kg",
    instructions=(
        "Answer only from these tools' results and cite the sources describe returns. "
        "Order: schema → find → describe → query; graph draws relations as a Mermaid diagram. "
        "To add or change notes: find (avoid duplicates) → write with dry_run → write."
    ),
)
READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False)


def _root() -> Path:
    # 매 호출마다 읽음 — 테스트·다른 vault 지정용 KG_ROOT, 없으면 작업 디렉터리
    return Path(os.environ.get("KG_ROOT", "."))


def _read(call):
    try:
        return call()
    except ReadError as exc:
        raise ToolError(str(exc)) from None


@mcp.tool(annotations=READ)
def schema(class_name: str | None = None) -> dict[str, Any]:
    """Start here. Overview of the knowledge graph: classes, properties (declared and undeclared) with reading direction, reserved keys, example questions. Pass class_name for one class's detail."""
    root = _root()
    return _read(lambda: explore.schema(validate(root), root, class_name))


@mcp.tool(annotations=READ)
def find(text: str, type: str | None = None, limit: int = 10) -> dict[str, Any]:
    """Get IRIs by name (label, alias, id or file name), optionally only instances of a class. Use the IRIs it returns; never guess IRIs or predicates."""
    return _read(lambda: explore.find(validate(_root()), text, type, limit))


@mcp.tool(annotations=READ)
def describe(ref: str, limit: int = 50) -> dict[str, Any]:
    """Every fact about one node (CURIE, IRI or exact name), outgoing and incoming, with labels and the sources to cite."""
    return _read(lambda: explore.describe(validate(_root()), ref, limit))


@mcp.tool(annotations=READ)
def query(sparql: str, limit: int = 100, timeout: float = QUERY_SECONDS) -> dict[str, Any]:
    """Read-only, local-only SPARQL SELECT/ASK/CONSTRUCT. Prefixes kb rdf rdfs owl xsd skos dcterms prov schema need no PREFIX. Project ?x and its rdfs:label. On no rows, recheck schema/find instead of retrying. Graph lookups stop after timeout seconds (default 10); raise it only for a query that must scan a lot."""
    kg = validate(_root())
    return _read(lambda: {**run_query(kg.graph, sparql, limit, timeout), "graph_errors": len(kg.errors)})


@mcp.tool(annotations=READ)
def graph(ref: str | None = None, depth: int = 1, limit: int = 60) -> dict[str, Any]:
    """Mermaid flowchart of relations, arcs named by the note key (publishedBy, sources). Pass ref for one node's neighbourhood within depth hops; omit it for every relation. At most 500 arcs (Mermaid's edge cap)."""
    return _read(lambda: explore.graph(validate(_root()), ref, depth, limit))


@mcp.tool(annotations=READ)
def examples() -> dict[str, Any]:
    """Validated example questions with their SPARQL, to adapt instead of writing a query from scratch."""
    root = _root()
    return _read(lambda: {"examples": list_examples(root), "graph_errors": len(validate(root).errors)})


@mcp.tool(annotations=WRITE)
def write(changes: list[Change], dry_run: bool = False) -> dict[str, Any]:
    """Create or update reference, entity, class and property notes as one change set. It is written only if the whole vault then passes kg check, all files or none; otherwise every problem comes back at once. Run find first to avoid duplicates and dry_run first to see the diff. Links are "[[name]]"; entity facts need source; id never changes; nothing is deleted, renamed, staged or committed — stage created notes before committing."""
    try:
        return write_changes(_root(), changes, dry_run)
    except WriteError as exc:
        raise ToolError(str(exc)) from None


if __name__ == "__main__":
    mcp.run()

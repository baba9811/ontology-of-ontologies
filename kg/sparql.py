"""Read-only, local-only SPARQL over the vault graph."""

from rdflib import Graph, Literal, URIRef
from rdflib.plugins.sparql import prepareQuery
from rdflib.plugins.sparql.parser import parseUpdate
from rdflib.plugins.sparql.sparql import Query

from kg.rdf import PREFIXES

EMPTY_HINT = "no rows — check predicates and IRIs with schema/find before retrying"


class ReadError(ValueError):
    """Bad input to a read; the message alone tells an agent what to fix."""


def term(graph: Graph, node) -> str | None:
    if node is None:
        return None
    if isinstance(node, URIRef):
        return graph.namespace_manager.normalizeUri(node)
    if isinstance(node, Literal):
        return str(node)
    return node.n3()


def _forbidden(node) -> str | None:
    """First feature that reaches beyond the vault graph: SERVICE, FROM or GRAPH."""
    if isinstance(node, dict):
        if getattr(node, "name", None) == "ServiceGraphPattern":
            return "SERVICE"
        # CompValue.get 은 없는 키에 키 이름을 돌려줌 — dict.get 으로 직접 조회
        if dict.get(node, "datasetClause"):
            return "FROM"
        if getattr(node, "name", None) == "Graph":
            return "GRAPH"
        children = node.values()
    elif isinstance(node, (list, tuple)):
        children = node
    else:
        return None
    for child in children:
        found = _forbidden(child)
        if found:
            return found
    return None


def prepare(text: str) -> Query:
    try:
        query = prepareQuery(text, initNs=PREFIXES)
    except Exception as exc:  # pyparsing and rdflib raise several unrelated exception types
        try:
            parseUpdate(text)
        except Exception:
            raise ReadError(f"SPARQL parse error: {str(exc).splitlines()[0]}") from None
        raise ReadError("read-only: SPARQL Update is not allowed") from None
    # ⚠ rdflib 은 SERVICE 를 실제 HTTP 로 실행 — 실행 전에 막아야 외부 요청 없음
    found = _forbidden(query.algebra)
    if found:
        raise ReadError(f"local-only: {found} is not allowed")
    return query


def run_query(graph: Graph, text: str, limit: int = 100) -> dict:
    if limit < 1:
        raise ReadError("limit must be at least 1")
    result = graph.query(prepare(text))
    if result.type == "ASK":
        return {"type": "ASK", "answer": bool(result.askAnswer)}
    if result.type == "SELECT":
        names = [str(v) for v in result.vars]
        rows: list[dict] = []
        truncated = False
        for row in result:
            if len(rows) == limit:
                truncated = True
                break
            rows.append({name: term(graph, row[name]) for name in names})
        out = {"type": "SELECT", "vars": names, "rows": rows, "truncated": truncated}
        if not rows:
            out["hint"] = EMPTY_HINT
        return out
    triples = list(result)
    capped = Graph()
    for prefix, namespace in graph.namespaces():
        capped.bind(prefix, namespace)
    for triple in triples[:limit]:
        capped.add(triple)
    return {"type": result.type, "turtle": capped.serialize(format="turtle"), "truncated": len(triples) > limit}

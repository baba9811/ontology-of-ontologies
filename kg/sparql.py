"""Read-only, local-only SPARQL over the vault graph."""

import math
import time
from pathlib import Path

from rdflib import Graph, Literal, URIRef
from rdflib.plugins.sparql import prepareQuery
from rdflib.plugins.sparql.parser import PN_LOCAL, parseUpdate
from rdflib.plugins.sparql.sparql import Query

from kg.notes import vault_files
from kg.rdf import ID_PATTERN, PREFIXES

QUERY_DIR = "ontology/queries/"
QUESTION = "# question:"
EMPTY_HINT = "no rows — check predicates and IRIs with schema/find before retrying"
QUERY_SECONDS = 10


class ReadError(ValueError):
    """Bad input to a read; the message alone tells an agent what to fix."""


def term(graph: Graph, node) -> str | None:
    if node is None:
        return None
    if isinstance(node, URIRef):
        # CURIE 는 SPARQL 과 resolve 둘 다 읽을 수 있을 때만 — `kb:topic.`·`kb:a%20b` 는 <IRI> 로
        prefix, sep, local = graph.namespace_manager.normalizeUri(node).partition(":")
        if sep and prefix in PREFIXES and PN_LOCAL.re.fullmatch(local) and ID_PATTERN.fullmatch(local):
            return f"{prefix}:{local}"
        return f"<{node}>"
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
            update = parseUpdate(text)
        except Exception:
            raise ReadError(f"SPARQL parse error: {str(exc).splitlines()[0]}") from None
        # 빈 문자열·주석·PREFIX 만 있는 텍스트도 문법상 빈 Update — 쓰기 거부로 오인 방지
        if not dict.get(update, "request"):
            raise ReadError("empty query: write a SELECT, ASK or CONSTRUCT") from None
        raise ReadError("read-only: SPARQL Update is not allowed") from None
    # ⚠ rdflib 은 SERVICE 를 실제 HTTP 로 실행 — 실행 전에 막아야 외부 요청 없음
    found = _forbidden(query.algebra)
    if found:
        raise ReadError(f"local-only: {found} is not allowed")
    return query


class _Timeout(Exception):
    pass


class _Timed(Graph):
    """The same store, but every triple lookup past the deadline aborts evaluation — rdflib has no query timeout."""

    def __init__(self, graph: Graph, seconds: float):
        super().__init__(store=graph.store, identifier=graph.identifier, namespace_manager=graph.namespace_manager)
        self.deadline = time.monotonic() + seconds

    def triples(self, pattern):
        if time.monotonic() > self.deadline:
            raise _Timeout
        return super().triples(pattern)


def run_query(graph: Graph, text: str, limit: int = 100, timeout: float = QUERY_SECONDS) -> dict:
    if limit < 1:
        raise ReadError("limit must be at least 1")
    try:
        seconds = float(timeout)
    except (TypeError, ValueError, OverflowError):
        seconds = math.nan
    # 무한대는 데드라인을 끔 — 긴 스캔도 유한한 값으로만
    if not (seconds > 0 and math.isfinite(seconds)):
        raise ReadError("timeout must be a positive, finite number of seconds")
    prepared = prepare(text)
    try:
        return _evaluate(graph, _Timed(graph, seconds), prepared, limit)
    except _Timeout:
        raise ReadError(
            f"query timed out after {seconds:g} s of graph lookups — use more specific patterns, or raise timeout"
        ) from None
    except Exception as exc:  # 문법은 맞아도 rdflib 이 실행 못 하는 질의 — 결과 순회 중에 터짐
        message = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        raise ReadError(f"SPARQL evaluation error: {message}") from None


def _evaluate(graph: Graph, timed: Graph, prepared: Query, limit: int) -> dict:
    result = timed.query(prepared)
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


def examples(root: Path, tracked_only: bool = False) -> list[dict]:
    """The example queries in ontology/queries/, with the question each one answers."""
    found = []
    for rel in sorted(vault_files(Path(root), ".rq", tracked_only)):
        if not rel.startswith(QUERY_DIR):
            continue
        text = (Path(root) / rel).read_text(encoding="utf-8")
        first = text.splitlines()[0] if text else ""
        question = first[len(QUESTION):].strip() if first.startswith(QUESTION) else None
        found.append({"file": rel, "question": question, "query": text})
    return found


def check_examples(graph: Graph, root: Path, tracked_only: bool = False) -> list[str]:
    """Errors for examples that lack a question, break the read rules, or return nothing."""
    errors = []
    for example in examples(root, tracked_only):
        rel = example["file"]
        if example["question"] is None:
            errors.append(f"{rel}: missing '{QUESTION}' first line")
            continue
        try:
            result = run_query(graph, example["query"], limit=1)
        except Exception as exc:  # ReadError or an evaluation error inside rdflib
            errors.append(f"{rel}: {str(exc).splitlines()[0]}")
            continue
        if result["type"] == "SELECT" and not result["rows"]:
            errors.append(f"{rel}: returns no rows")
        elif result["type"] == "ASK" and not result["answer"]:
            errors.append(f"{rel}: ASK answer is false")
    return errors

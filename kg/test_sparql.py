import time

import pytest
import rdflib.plugins.sparql.evaluate
from rdflib import Graph

from kg.shapes import validate
from kg.sparql import ReadError, check_examples, examples, run_query

MORE_STANDARDS = {
    f"entities/s{i}.md": f'---\ntype: "[[Standard]]"\nid: s{i}\nsources: ["[[src]]"]\n---\n' for i in (1, 2)
}


def graph(root):
    return validate(root).graph


def test_select_returns_vars_and_curie_rows(make_vault):
    result = run_query(graph(make_vault()), "SELECT ?s WHERE { ?s a kb:Standard }")
    assert result == {"type": "SELECT", "vars": ["s"], "rows": [{"s": "kb:개념"}], "truncated": False}


def test_select_truncates_at_limit(make_vault):
    result = run_query(graph(make_vault(**MORE_STANDARDS)), "SELECT ?s WHERE { ?s a kb:Standard }", limit=2)
    assert len(result["rows"]) == 2
    assert result["truncated"] is True


def test_empty_select_has_hint(make_vault):
    result = run_query(graph(make_vault()), "SELECT ?s WHERE { ?s a kb:Nothing }")
    assert result["rows"] == []
    assert "find" in result["hint"]


def test_ask(make_vault):
    assert run_query(graph(make_vault()), "ASK { ?s a kb:Standard }") == {"type": "ASK", "answer": True}


def test_construct_returns_turtle(make_vault):
    result = run_query(graph(make_vault()), "CONSTRUCT { ?s a kb:Standard } WHERE { ?s a kb:Standard }")
    assert result["type"] == "CONSTRUCT"
    assert result["truncated"] is False
    assert len(Graph().parse(data=result["turtle"], format="turtle")) == 1


@pytest.mark.parametrize(
    "text",
    [
        "INSERT DATA { kb:a kb:b kb:c }",
        "# note\nPREFIX ex: <http://e/>\nDELETE WHERE { ?s ?p ?o }",
        "LOAD <http://example.org/>",
    ],
)
def test_update_rejected(make_vault, text):
    g = graph(make_vault())
    size = len(g)
    with pytest.raises(ReadError, match="^read-only: SPARQL Update is not allowed$"):
        run_query(g, text)
    assert len(g) == size


@pytest.mark.parametrize(
    "text",
    [
        "SELECT * WHERE { SERVICE <http://127.0.0.1:9/> { ?s ?p ?o } }",
        "SELECT * WHERE { { SELECT ?s WHERE { SERVICE SILENT <http://127.0.0.1:9/> { ?s ?p ?o } } } }",
        "SELECT * FROM <file:///etc/hosts> WHERE { ?s ?p ?o }",
        "SELECT * FROM NAMED <http://x/> WHERE { GRAPH ?g { ?s ?p ?o } }",
    ],
)
def test_remote_and_dataset_rejected(make_vault, monkeypatch, text):
    # rdflib 이 evaluate 모듈에 import 한 urlopen 을 바꿔야 실제 SERVICE 요청이 걸림
    monkeypatch.setattr(rdflib.plugins.sparql.evaluate, "urlopen", lambda *a, **k: pytest.fail("network access"))
    with pytest.raises(ReadError, match="^local-only:"):
        run_query(graph(make_vault()), text)


def test_parse_error_message(make_vault):
    with pytest.raises(ReadError) as info:
        run_query(graph(make_vault()), "SELECT * WHERE { ?s ?p ?o ")
    assert str(info.value).startswith("SPARQL parse error:")
    assert "line:1" in str(info.value)


def test_own_prefix_declaration_works(make_vault):
    text = "PREFIX kb: <https://ontology-of-ontologies.example/>\nSELECT ?s WHERE { ?s a kb:Standard }"
    assert run_query(graph(make_vault()), text)["rows"] == [{"s": "kb:개념"}]


def test_limit_below_one_rejected(make_vault):
    with pytest.raises(ReadError, match="^limit must be at least 1$"):
        run_query(graph(make_vault()), "ASK { ?s ?p ?o }", limit=0)


GOOD_EXAMPLE = "# question: 표준은?\nSELECT ?s WHERE { ?s a kb:Standard }\n"


def test_examples_lists_question_and_text(make_vault):
    root = make_vault(**{"ontology/queries/q.rq": GOOD_EXAMPLE, "ontology/queries/note.md": "# not a query\n"})
    assert examples(root) == [{"file": "ontology/queries/q.rq", "question": "표준은?", "query": GOOD_EXAMPLE}]


def test_check_examples_flags_each_failure(make_vault):
    root = make_vault(**{
        "ontology/queries/a-no-header.rq": "SELECT ?s WHERE { ?s a kb:Standard }\n",
        "ontology/queries/b-parse.rq": "# question: x\nSELECT ?s WHERE { ?s\n",
        "ontology/queries/c-empty.rq": "# question: x\nSELECT ?s WHERE { ?s a kb:Nothing }\n",
        "ontology/queries/d-ask.rq": "# question: x\nASK { ?s a kb:Nothing }\n",
        "ontology/queries/e-service.rq": "# question: x\nSELECT * WHERE { SERVICE <http://127.0.0.1:9/> { ?s ?p ?o } }\n",
    })
    errors = check_examples(graph(root), root)
    assert errors[0] == "ontology/queries/a-no-header.rq: missing '# question:' first line"
    assert errors[1].startswith("ontology/queries/b-parse.rq: SPARQL parse error:")
    assert errors[2] == "ontology/queries/c-empty.rq: returns no rows"
    assert errors[3] == "ontology/queries/d-ask.rq: ASK answer is false"
    assert errors[4] == "ontology/queries/e-service.rq: local-only: SERVICE is not allowed"
    assert len(errors) == 5


def test_check_examples_passes_good_one(make_vault):
    root = make_vault(**{"ontology/queries/q.rq": GOOD_EXAMPLE})
    assert check_examples(graph(root), root) == []


def test_evaluation_error_is_read_error(make_vault):
    with pytest.raises(ReadError, match="^SPARQL evaluation error:"):
        run_query(graph(make_vault()), "SELECT (EXISTS { ?s ?p ?o } AS ?e) WHERE { }")


@pytest.mark.parametrize("text", ["", "# only a comment\n", "PREFIX x: <https://example.org/>"])
def test_empty_query_is_not_called_an_update(make_vault, text):
    with pytest.raises(ReadError, match="empty query"):
        run_query(graph(make_vault()), text)


CROSS = "SELECT (COUNT(*) AS ?n) WHERE { ?a ?b ?c . ?d ?e ?f . ?g ?h ?i . ?j ?k ?l . ?m ?n2 ?o }"


def test_query_times_out(make_vault):
    started = time.monotonic()
    with pytest.raises(ReadError, match="timed out after 0.5 s"):
        run_query(graph(make_vault()), CROSS, timeout=0.5)
    assert time.monotonic() - started < 5


@pytest.mark.parametrize("timeout", [0, -1, float("nan"), float("inf"), 10**309])
def test_timeout_must_be_positive_and_finite(make_vault, timeout):
    with pytest.raises(ReadError, match="timeout must be a positive, finite number of seconds"):
        run_query(graph(make_vault()), "ASK { ?s ?p ?o }", timeout=timeout)

import urllib.request

import pytest
from rdflib import Graph

from kg.shapes import validate
from kg.sparql import ReadError, run_query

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
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("network access"))
    with pytest.raises(ReadError, match="^local-only:"):
        run_query(graph(make_vault()), text)


def test_parse_error_message(make_vault):
    with pytest.raises(ReadError) as info:
        run_query(graph(make_vault()), "SELECT * WHERE { ?s ?p ?o ")
    assert str(info.value).startswith("SPARQL parse error:")
    assert "line:1" in str(info.value)


def test_own_prefix_declaration_works(make_vault):
    text = "PREFIX kb: <https://kyubum-ontology.example/>\nSELECT ?s WHERE { ?s a kb:Standard }"
    assert run_query(graph(make_vault()), text)["rows"] == [{"s": "kb:개념"}]


def test_limit_below_one_rejected(make_vault):
    with pytest.raises(ReadError, match="^limit must be at least 1$"):
        run_query(graph(make_vault()), "ASK { ?s ?p ?o }", limit=0)

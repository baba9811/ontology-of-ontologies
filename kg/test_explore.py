import unicodedata

import pytest

from kg.conftest import write_files
from kg.explore import describe, find
from kg.shapes import validate
from kg.sparql import ReadError


@pytest.fixture
def kg(rich_vault):
    return validate(rich_vault)


def first(result):
    return result["matches"][0]


def test_find_exact_label_first(kg):
    match = first(find(kg, "sparql"))
    assert match["iri"] == "kb:sparql"
    assert match["matched"] == "label"
    assert match["types"] == ["kb:Standard"]
    assert match["note"] == "entities/sparql.md"


def test_find_alias_and_reverse_containment(kg):
    match = first(find(kg, "query language"))
    assert (match["iri"], match["matched"]) == ("kb:sparql", "alias")
    assert first(find(kg, "SPARQL 1.1"))["iri"] == "kb:sparql"


def test_find_nfd_input_matches_hangul(kg):
    assert first(find(kg, unicodedata.normalize("NFD", "개념")))["iri"] == "kb:개념"


def test_find_type_filter_includes_subclasses(rich_vault):
    write_files(rich_vault, {
        "ontology/classes/Recommendation.md": '---\ntype: class\nid: Recommendation\ncomment: 권고안\nsubClassOf: "[[Standard]]"\n---\n',
        "entities/rec.md": '---\ntype: "[[Recommendation]]"\nid: rec\nsources: ["[[src]]"]\n---\n',
    })
    kg = validate(rich_vault)
    assert "kb:rec" in [m["iri"] for m in find(kg, "rec", type="Standard")["matches"]]
    assert find(kg, "w3c", type="Standard")["matches"] == []


def test_find_limit(kg):
    assert len(find(kg, "s", limit=1)["matches"]) == 1


def test_find_covers_schema_terms(kg):
    assert first(find(kg, "publishedBy"))["iri"] == "kb:publishedBy"


def test_describe_facts_labels_and_sources(kg):
    d = describe(kg, "kb:sparql")
    assert d["types"] == [{"iri": "kb:Standard", "label": "Standard"}]
    fact = next(f for f in d["outgoing"] if f["predicate"] == "kb:publishedBy")
    assert (fact["value"], fact["value_label"], fact["predicate_label"]) == ("kb:w3c", "W3C", "publishedBy")
    assert d["sources"][0]["iri"] == "kb:src"
    assert d["sources"][0]["facts"]["dcterms:title"] == "Source Title"
    assert d["note"] == "entities/sparql.md"
    assert d["aliases"] == ["SPARQL Query Language"]
    assert not {"rdf:type", "rdfs:label", "prov:wasDerivedFrom"} & {f["predicate"] for f in d["outgoing"]}


def test_describe_incoming(kg):
    incoming = describe(kg, "w3c")["incoming"]
    assert {"subject": "kb:sparql", "subject_label": "SPARQL", "predicate": "kb:publishedBy", "predicate_label": "publishedBy"} in incoming


def test_describe_by_name_curie_and_iri(kg):
    for ref in ("SPARQL", "kb:sparql", "https://kyubum-ontology.example/sparql"):
        assert describe(kg, ref)["iri"] == "kb:sparql"


def test_describe_ambiguous_lists_candidates(rich_vault):
    write_files(rich_vault, {
        f"entities/{n}.md": f'---\ntype: "[[Standard]]"\nid: {n}\nlabel: Dup\nsources: ["[[src]]"]\n---\n' for n in ("d1", "d2")
    })
    with pytest.raises(ReadError) as info:
        describe(validate(rich_vault), "Dup")
    assert str(info.value).startswith("ambiguous 'Dup':")
    assert "kb:d1" in str(info.value) and "kb:d2" in str(info.value)


def test_describe_unknown(kg):
    with pytest.raises(ReadError, match="^no match for 'zzz'"):
        describe(kg, "zzz")


def test_describe_outside_term(kg):
    d = describe(kg, "prov:Entity")
    assert d["note"] is None
    assert any(i["subject"] == "kb:Reference" and i["predicate"] == "rdfs:subClassOf" for i in d["incoming"])


def test_describe_truncates(kg):
    d = describe(kg, "kb:sparql", limit=1)
    assert d["truncated"]["outgoing"] is True
    assert len(d["outgoing"]) == 1


def test_reads_survive_graph_errors(rich_vault):
    write_files(rich_vault, {"entities/broken.md": '---\ntype: "[[Missing]]"\nid: broken\n---\n'})
    result = find(validate(rich_vault), "sparql")
    assert first(result)["iri"] == "kb:sparql"
    assert result["graph_errors"] >= 1

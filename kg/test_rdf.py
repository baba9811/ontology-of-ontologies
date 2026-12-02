from pathlib import Path

from rdflib import Graph, Literal, Namespace
from rdflib.compare import isomorphic
from rdflib.namespace import OWL, PROV, RDF, RDFS, SKOS

from kg.rdf import KB, build

SCHEMA = Namespace("https://schema.org/")
STANDARD = "---\ntype: class\nid: Standard\ncomment: 표준 문서\n---\n"


def vault(root: Path, files: dict[str, str]):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return build(root)


def has_error(result, *words):
    return any(all(w in e for w in words) for e in result.errors)


def has_warning(result, *words):
    return any(all(w in w_ for w in words) for w_ in result.warnings)


def test_class_note_emits_owl_class_label_comment(tmp_path):
    g = vault(tmp_path, {"ontology/classes/Standard.md": STANDARD}).graph
    assert (KB.Standard, RDF.type, OWL.Class) in g
    assert (KB.Standard, RDFS.label, Literal("Standard")) in g
    assert (KB.Standard, RDFS.comment, Literal("표준 문서", lang="ko")) in g


def test_entity_type_links_to_class(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Standard.md": STANDARD,
        "entities/sparql.md": '---\ntype: "[[Standard]]"\nid: sparql\n---\n',
    })
    assert result.errors == []
    assert (KB.sparql, RDF.type, KB.Standard) in result.graph


def test_iri_uses_id_not_file_name(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Standard.md": STANDARD,
        "entities/sparql-1-1.md": '---\ntype: "[[Standard]]"\nid: sparql\n---\n',
    })
    assert (KB.sparql, RDF.type, KB.Standard) in result.graph
    assert has_warning(result, "id differs from file name", "entities/sparql-1-1.md")


def test_entity_without_id_warns(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Standard.md": STANDARD,
        "entities/sparql.md": '---\ntype: "[[Standard]]"\n---\n',
    })
    assert result.errors == []
    assert (KB.sparql, RDF.type, KB.Standard) in result.graph
    assert has_warning(result, "no id", "entities/sparql.md")


def test_schema_note_without_id_is_error(tmp_path):
    result = vault(tmp_path, {"ontology/classes/Standard.md": "---\ntype: class\n---\n"})
    assert has_error(result, "ontology/classes/Standard.md", "id")


def test_invalid_and_duplicate_ids_are_errors(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Standard.md": STANDARD,
        "entities/a.md": '---\ntype: "[[Standard]]"\nid: "a b"\n---\n',
        "entities/b.md": '---\ntype: "[[Standard]]"\nid: same\n---\n',
        "entities/c.md": '---\ntype: "[[Standard]]"\nid: SAME\n---\n',
    })
    assert has_error(result, "entities/a.md", "invalid id")
    assert has_error(result, "duplicate id", "entities/b.md", "entities/c.md")


def test_iri_override_emits_nothing_about_external_term(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Thing.md": '---\ntype: class\nid: Thing\niri: "prov:Entity"\ncomment: x\n---\n',
        "entities/a.md": '---\ntype: "[[Thing]]"\nid: a\n---\n',
    })
    assert result.errors == []
    assert not list(result.graph.triples((PROV.Entity, None, None)))
    assert (KB.a, RDF.type, PROV.Entity) in result.graph


def test_schema_key_values(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Thing.md": "---\ntype: class\nid: Thing\n---\n",
        "ontology/classes/A.md": '---\ntype: class\nid: A\nsubClassOf: "[[Thing]]"\n---\n',
        "ontology/classes/B.md": '---\ntype: class\nid: B\nsubClassOf: "prov:Entity"\n---\n',
        "ontology/classes/C.md": '---\ntype: class\nid: C\nsubClassOf: "https://schema.org/Thing"\n---\n',
        "ontology/classes/D.md": "---\ntype: class\nid: D\nsubClassOf: 5\n---\n",
        "entities/e.md": '---\ntype: "[[Thing]]"\nid: e\nsubClassOf: "[[Thing]]"\n---\n',
    })
    g = result.graph
    assert (KB.A, RDFS.subClassOf, KB.Thing) in g
    assert (KB.B, RDFS.subClassOf, PROV.Entity) in g
    assert (KB.C, RDFS.subClassOf, SCHEMA.Thing) in g
    assert has_error(result, "ontology/classes/D.md", "subClassOf")
    assert has_error(result, "entities/e.md", "not allowed on")
    assert len(result.errors) == 2


def test_type_literal_is_error(tmp_path):
    result = vault(tmp_path, {"references/r.md": "---\ntype: reference\nid: r\n---\n"})
    assert has_error(result, "references/r.md", "type")


def test_type_link_to_non_class_warns(tmp_path):
    result = vault(tmp_path, {
        "entities/a.md": '---\ntype: "[[b]]"\nid: a\n---\n',
        "entities/b.md": '---\ntype: "[[a]]"\nid: b\n---\n',
    })
    assert result.errors == []
    assert has_warning(result, "type links to non-class", "entities/a.md")


def test_sources_maps_to_was_derived_from(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Standard.md": STANDARD,
        "references/w3c-sparql.md": '---\ntype: "[[Standard]]"\nid: w3c-sparql\n---\n',
        "entities/sparql.md": '---\ntype: "[[Standard]]"\nid: sparql\nsources: ["[[w3c-sparql]]"]\n---\n',
    })
    assert result.errors == []
    assert (KB.sparql, PROV.wasDerivedFrom, KB["w3c-sparql"]) in result.graph


def test_sources_non_link_is_error(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Standard.md": STANDARD,
        "entities/sparql.md": '---\ntype: "[[Standard]]"\nid: sparql\nsources: W3C\n---\n',
    })
    assert has_error(result, "entities/sparql.md", "sources")


def test_aliases_language_tags(tmp_path):
    g = vault(tmp_path, {
        "ontology/classes/Standard.md": STANDARD,
        "entities/sparql.md": '---\ntype: "[[Standard]]"\nid: sparql\naliases: ["SPARQL Query", "스파클"]\n---\n',
    }).graph
    assert (KB.sparql, SKOS.altLabel, Literal("SPARQL Query", lang="en")) in g
    assert (KB.sparql, SKOS.altLabel, Literal("스파클", lang="ko")) in g


def test_korean_id_round_trips_through_turtle(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Standard.md": STANDARD,
        "entities/개념.md": '---\ntype: "[[Standard]]"\nid: 개념\n---\n',
    })
    assert (KB["개념"], RDF.type, KB.Standard) in result.graph
    again = Graph().parse(data=result.graph.serialize(format="turtle"), format="turtle")
    assert isomorphic(result.graph, again)


def test_turtle_merge(tmp_path):
    prefix = "@prefix kb: <https://kyubum-ontology.example/> .\n"
    result = vault(tmp_path, {
        "ontology/extra.ttl": prefix + "kb:x kb:y kb:z .\n",
        "ontology/broken.ttl": "kb:x kb:y kb:z .\n",
        "ontology/shapes/s.ttl": prefix + "kb:shape kb:y kb:z .\n",
    })
    assert (KB.x, KB.y, KB.z) in result.graph
    assert has_error(result, "broken.ttl")
    assert not list(result.graph.triples((KB.shape, None, None)))


def test_dangling_type_link_is_error(tmp_path):
    result = vault(tmp_path, {"entities/a.md": '---\ntype: "[[Missing]]"\nid: a\n---\n'})
    assert has_error(result, "entities/a.md", "type", "dangling")

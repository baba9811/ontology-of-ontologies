from pathlib import Path

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import DCTERMS, OWL, PROV, RDF, RDFS, SKOS

from kg.rdf import BASE, KB, build
from kg.shapes import validate

SCHEMA = Namespace("https://schema.org/")
# rdflib 의 XSD DefinedNamespace 는 pytest 수집 시 경고 유발 — 일반 Namespace 로 대체
XSD = Namespace("http://www.w3.org/2001/XMLSchema#")
STANDARD = "---\ntype: class\nid: Standard\ncomment: 표준 문서\n---\n"
REFERENCE = "---\ntype: class\nid: Reference\ncomment: 출처\n---\n"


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


def test_label_defaults_to_title_then_file_name(tmp_path):
    g = vault(tmp_path, {
        "ontology/classes/Reference.md": REFERENCE,
        "references/zep.md": '---\ntype: "[[Reference]]"\nid: zep\ntitle: "Zep: A Temporal Knowledge Graph"\n---\n',
        "references/named.md": '---\ntype: "[[Reference]]"\nid: named\nlabel: Named\ntitle: Long Title\n---\n',
        "references/bare.md": '---\ntype: "[[Reference]]"\nid: bare\n---\n',
    }).graph
    assert set(g.objects(KB.zep, RDFS.label)) == {Literal("Zep: A Temporal Knowledge Graph", lang="en")}
    assert set(g.objects(KB.named, RDFS.label)) == {Literal("Named", lang="en")}
    assert set(g.objects(KB.bare, RDFS.label)) == {Literal("bare")}


def test_sources_maps_to_was_derived_from(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Standard.md": STANDARD,
        "ontology/classes/Reference.md": REFERENCE,
        "references/w3c-sparql.md": '---\ntype: "[[Reference]]"\nid: w3c-sparql\n---\n',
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
    prefix = "@prefix kb: <https://ontology-of-ontologies.example/> .\n"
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


# ---- relations, attributes, property typing, report ----

W3C = '---\ntype: "[[Organization]]"\nid: w3c\nsources: ["[[src]]"]\n---\n'
ORG = "---\ntype: class\nid: Organization\ncomment: 조직\n---\n"
SRC = '---\ntype: "[[Reference]]"\nid: src\n---\n'


def entity(id_: str, extra: str = "") -> str:
    return f'---\ntype: "[[Standard]]"\nid: {id_}\nsources: ["[[src]]"]\n{extra}---\n'


def base_files(**more):
    return {
        "ontology/classes/Standard.md": STANDARD,
        "ontology/classes/Organization.md": ORG,
        "ontology/classes/Reference.md": REFERENCE,
        "references/src.md": SRC,
        "entities/w3c.md": W3C,
        **more,
    }


def test_link_value_becomes_relation(tmp_path):
    result = vault(tmp_path, base_files(**{"entities/sparql.md": entity("sparql", 'publishedBy: "[[w3c]]"\n')}))
    assert result.errors == []
    assert (KB.sparql, KB.publishedBy, KB.w3c) in result.graph


def test_list_of_links(tmp_path):
    g = vault(tmp_path, base_files(**{
        "entities/a.md": entity("a"),
        "entities/b.md": entity("b", 'relatedTo: ["[[a]]", "[[w3c]]"]\n'),
    })).graph
    assert (KB.b, KB.relatedTo, KB.a) in g
    assert (KB.b, KB.relatedTo, KB.w3c) in g


def test_attribute_literal_types(tmp_path):
    extra = (
        'version: "1.1"\nyear: 2013\nratio: 1.5\nverified: true\nchecked: 2026-12-02\n'
        'quoted: "2026-12-02"\nurl: "https://x.org"\nempty: ""\nmixedNulls: [null, "a"]\n'
    )
    result = vault(tmp_path, base_files(**{"entities/a.md": entity("a", extra)}))
    g = result.graph
    assert result.errors == []

    def value(key):
        values = list(g.objects(KB.a, KB[key]))
        assert len(values) == 1, (key, values)
        return values[0]

    assert value("version") == Literal("1.1")
    assert value("year").datatype == XSD.integer
    assert value("ratio").datatype == XSD.decimal
    assert value("verified").datatype == XSD.boolean
    assert value("checked").datatype == XSD.date
    assert value("quoted").datatype == XSD.date
    assert value("url").datatype == XSD.anyURI
    assert not list(g.objects(KB.a, KB.empty))
    assert value("mixedNulls") == Literal("a")


def test_declared_property_matches_by_id_ignoring_case(tmp_path):
    result = vault(tmp_path, base_files(**{
        "ontology/properties/published-by-old.md": "---\ntype: property\nid: publishedBy\ncomment: 발행 주체\n---\n",
        "entities/sparql.md": entity("sparql", 'publishedby: "[[w3c]]"\n'),
    }))
    assert (KB.sparql, KB.publishedBy, KB.w3c) in result.graph
    assert not has_warning(result, "undeclared key")
    assert not has_warning(result, "possible duplicate keys")


def test_declared_property_iri_override(tmp_path):
    result = vault(tmp_path, base_files(**{
        "ontology/properties/title.md": '---\ntype: property\nid: title\niri: "dcterms:title"\n---\n',
        "entities/a.md": entity("a", "title: X\n"),
    }))
    assert (KB.a, DCTERMS.title, Literal("X")) in result.graph
    assert not list(result.graph.triples((DCTERMS.title, None, None)))


CITO = Namespace("http://purl.org/spar/cito/")


def test_cites_maps_to_cito(tmp_path):
    result = vault(tmp_path, base_files(**{
        "ontology/properties/cites.md": '---\ntype: property\nid: cites\ncomment: 인용\niri: "cito:cites"\n---\n',
        "ontology/classes/Paper.md": '---\ntype: class\nid: Paper\ncomment: 논문\nsubClassOf: "[[Reference]]"\n---\n',
        "references/a.md": '---\ntype: ["[[Reference]]", "[[Paper]]"]\nid: a\ncites: ["[[src]]"]\n---\n',
    }))
    assert result.errors == []
    assert (KB.a, CITO.cites, KB.src) in result.graph
    assert not list(result.graph.triples((CITO.cites, None, None)))


def test_property_typing(tmp_path):
    def prop(id_, extra=""):
        return f"---\ntype: property\nid: {id_}\ncomment: x\n{extra}---\n"

    result = vault(tmp_path, base_files(**{
        "ontology/properties/born.md": prop("born", 'range: "xsd:date"\n'),
        "ontology/properties/publishedBy.md": prop("publishedBy", 'range: "[[Organization]]"\n'),
        "ontology/properties/linksTo.md": prop("linksTo"),
        "ontology/properties/note.md": prop("note"),
        "ontology/properties/unused.md": prop("unused"),
        "entities/a.md": entity("a", 'linksTo: "[[w3c]]"\nnote: hello\n'),
    }))
    g = result.graph
    assert (KB.born, RDF.type, OWL.DatatypeProperty) in g
    assert (KB.publishedBy, RDF.type, OWL.ObjectProperty) in g
    assert (KB.linksTo, RDF.type, OWL.ObjectProperty) in g
    assert (KB.note, RDF.type, OWL.DatatypeProperty) in g
    assert (KB.unused, RDF.type, RDF.Property) in g
    assert has_warning(result, "rdf:Property: unused")


def test_undeclared_key_reported_not_error(tmp_path):
    result = vault(tmp_path, base_files(**{
        "entities/a.md": entity("a", 'buildsOn: "[[w3c]]"\n'),
        "entities/b.md": entity("b", 'buildsOn: "[[w3c]]"\n'),
    }))
    assert result.errors == []
    assert has_warning(result, "undeclared key 'buildsOn' (2 uses")
    assert not list(result.graph.triples((KB.buildsOn, RDF.type, None)))


def test_key_with_space_percent_encoded(tmp_path):
    result = vault(tmp_path, base_files(**{"entities/a.md": entity("a", "made by: someone\n")}))
    assert result.errors == []
    assert (KB.a, URIRef(BASE + "made%20by"), Literal("someone")) in result.graph
    assert has_warning(result, "percent-encoded key 'made by'")


def test_duplicate_key_candidates(tmp_path):
    result = vault(tmp_path, base_files(**{
        "entities/a.md": entity("a", 'relatedTo: "[[w3c]]"\nauthor: X\n'),
        "entities/b.md": entity("b", 'relatedto: "[[w3c]]"\nauthors: Y\n'),
    }))
    assert has_warning(result, "possible duplicate keys", "relatedTo", "relatedto")
    assert has_warning(result, "possible duplicate keys", "author", "authors")


def test_mixed_key_reported(tmp_path):
    result = vault(tmp_path, base_files(**{
        "entities/a.md": entity("a", 'about: "[[w3c]]"\n'),
        "entities/b.md": entity("b", "about: plain text\n"),
    }))
    assert has_warning(result, "mixed key 'about'")


def test_untyped_link_target_kept_and_reported(tmp_path):
    result = vault(tmp_path, base_files(**{
        "notes/study.md": "공부 노트\n",
        "entities/a.md": entity("a", 'explainedIn: "[[study]]"\n'),
    }))
    assert result.errors == []
    assert (KB.a, KB.explainedIn, KB.study) in result.graph
    assert has_warning(result, "untyped link target: notes/study.md")


def test_sources_warning_skips_reference_entities(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Reference.md": "---\ntype: class\nid: Reference\ncomment: 출처\n---\n",
        "ontology/classes/Standard.md": STANDARD,
        "references/r.md": '---\ntype: "[[Reference]]"\nid: r\n---\n',
        "entities/a.md": '---\ntype: "[[Standard]]"\nid: a\n---\n',
    })
    assert has_warning(result, "no sources: entities/a.md")
    assert not has_warning(result, "no sources: references/r.md")


def test_nested_mapping_value_skipped_with_warning(tmp_path):
    result = vault(tmp_path, base_files(**{"entities/a.md": entity("a", "nested:\n  k: 1\n")}))
    assert result.errors == []
    assert has_warning(result, "unsupported value for 'nested' in entities/a.md")
    assert not list(result.graph.objects(KB.a, KB.nested))


def test_tags_and_cssclasses_ignored(tmp_path):
    g = vault(tmp_path, base_files(**{"entities/a.md": entity("a", "tags: [x]\ncssclasses: [y]\n")})).graph
    assert not list(g.objects(KB.a, KB.tags))
    assert not list(g.objects(KB.a, KB.cssclasses))


# ---- fixes: sources target, key case, commit scope for Turtle ----

def test_sources_must_link_to_reference_notes(tmp_path):
    result = vault(tmp_path, base_files(**{
        "notes/study.md": "x\n",
        "entities/a.md": entity("a").replace('["[[src]]"]', '["[[w3c]]", "[[study]]", "[[src]]"]'),
    }))
    assert has_error(result, "entities/a.md", "sources", "entities/w3c.md")
    assert has_error(result, "entities/a.md", "sources", "notes/study.md")
    assert len(result.errors) == 2
    assert (KB.a, PROV.wasDerivedFrom, KB.src) in result.graph


def test_reserved_keys_case_ignored(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Standard.md": STANDARD,
        "ontology/classes/Reference.md": "---\nTYPE: class\nID: Reference\ncomment: 출처\n---\n",
        "references/r.md": '---\nType: "[[Reference]]"\nId: r\n---\n',
        "entities/a.md": '---\nType: "[[Standard]]"\nID: a\nSources: ["[[r]]"]\n---\n',
    })
    assert result.errors == []
    assert (KB.a, RDF.type, KB.Standard) in result.graph
    assert (KB.a, PROV.wasDerivedFrom, KB.r) in result.graph
    assert not has_warning(result, "no sources")


def test_commit_scope_skips_untracked_turtle(tmp_path):
    import subprocess
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True)
    (tmp_path / "ontology").mkdir()
    (tmp_path / "ontology/scratch.ttl").write_text("not turtle\n", encoding="utf-8")
    assert build(tmp_path, tracked_only=True).errors == []
    assert has_error(build(tmp_path), "ontology/scratch.ttl")


BIBO = Namespace("http://purl.org/ontology/bibo/")
AUTHORS = '---\ntype: property\nid: authors\ncomment: 저자\niri: "dcterms:creator"\nlistIri: "bibo:authorList"\n---\n'


def seq_members(g, s, list_predicate):
    """Members of the one rdf:Seq under list_predicate, in rdf:_n order; numbering must be 1..n."""
    seqs = list(g.objects(s, list_predicate))
    assert len(seqs) == 1
    assert (seqs[0], RDF.type, RDF.Seq) in g
    prefix = f"{RDF}_"
    items = sorted((int(str(p)[len(prefix):]), o) for p, o in g.predicate_objects(seqs[0]) if str(p).startswith(prefix))
    assert [i for i, _ in items] == list(range(1, len(items) + 1))
    return [o for _, o in items]


def test_list_iri_keeps_order_and_duplicates(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Reference.md": REFERENCE,
        "ontology/properties/authors.md": AUTHORS,
        "references/fair.md": '---\ntype: "[[Reference]]"\nid: fair\nauthors: ["Wilkinson", "Kok", "Dumontier", "Kok"]\n---\n',
    })
    assert result.errors == []
    g = result.graph
    assert seq_members(g, KB.fair, BIBO.authorList) == [Literal(n) for n in ["Wilkinson", "Kok", "Dumontier", "Kok"]]
    assert set(g.objects(KB.fair, DCTERMS.creator)) == {Literal("Wilkinson"), Literal("Kok"), Literal("Dumontier")}
    assert result.lists == {DCTERMS.creator: BIBO.authorList}


def test_list_iri_scalar_value_and_skipped_items(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Reference.md": REFERENCE,
        "ontology/properties/authors.md": AUTHORS,
        "references/solo.md": '---\ntype: "[[Reference]]"\nid: solo\nauthors: "Solo"\n---\n',
        "references/gaps.md": '---\ntype: "[[Reference]]"\nid: gaps\nauthors: ["A", "", null, "B"]\n---\n',
        "references/none.md": '---\ntype: "[[Reference]]"\nid: none\nauthors: []\n---\n',
    })
    g = result.graph
    assert seq_members(g, KB.solo, BIBO.authorList) == [Literal("Solo")]
    assert seq_members(g, KB.gaps, BIBO.authorList) == [Literal("A"), Literal("B")]
    assert list(g.objects(KB.none, BIBO.authorList)) == []


def test_list_iri_links_become_iris(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Standard.md": STANDARD,
        "ontology/properties/steps.md": '---\ntype: property\nid: steps\ncomment: 단계\nlistIri: "kb:stepList"\n---\n',
        "entities/b.md": '---\ntype: "[[Standard]]"\nid: b\n---\n',
        "entities/a.md": '---\ntype: "[[Standard]]"\nid: a\nsteps: ["[[b]]", "[[a]]"]\n---\n',
    })
    assert result.errors == []
    assert seq_members(result.graph, KB.a, KB.stepList) == [KB.b, KB.a]
    assert (KB.steps, RDF.type, OWL.ObjectProperty) in result.graph


def test_list_iri_errors(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Standard.md": '---\ntype: class\nid: Standard\ncomment: 표준\nlistIri: "kb:x"\n---\n',
        "ontology/properties/bad.md": '---\ntype: property\nid: bad\ncomment: 나쁨\nlistIri: "nope:x"\n---\n',
        "entities/e.md": '---\ntype: "[[Standard]]"\nid: e\nlistIri: "kb:y"\n---\n',
    })
    assert has_error(result, "ontology/properties/bad.md", "listIri", "cannot expand")
    assert has_error(result, "ontology/classes/Standard.md", "listIri", "not allowed on class")
    assert has_error(result, "entities/e.md", "listIri", "not allowed on entity")


def test_list_iri_case_variant_keys_share_one_seq(tmp_path):
    result = vault(tmp_path, {
        "ontology/classes/Reference.md": REFERENCE,
        "ontology/properties/authors.md": AUTHORS,
        "references/r.md": '---\ntype: "[[Reference]]"\nid: r\nauthors: ["Zed", "Zed"]\nAuthors: ["Abe", "Abe"]\n---\n',
    })
    assert seq_members(result.graph, KB.r, BIBO.authorList) == [Literal(n) for n in ["Zed", "Zed", "Abe", "Abe"]]


def test_list_iri_must_pair_one_to_one(tmp_path):
    result = vault(tmp_path, {
        "ontology/properties/authors.md": AUTHORS,
        "ontology/properties/byline.md": '---\ntype: property\nid: byline\ncomment: 바이라인\niri: "dcterms:creator"\nlistIri: "kb:bylineList"\n---\n',
        "ontology/properties/editors.md": '---\ntype: property\nid: editors\ncomment: 편집자\nlistIri: "bibo:authorList"\n---\n',
    })
    assert has_error(result, "listIri", "dcterms:creator")
    assert has_error(result, "listIri", "bibo:authorList")


def test_list_iri_and_iri_reject_unsafe_iris(tmp_path):
    result = vault(tmp_path, {
        "ontology/properties/bad.md": '---\ntype: property\nid: bad\ncomment: 나쁨\nlistIri: "https://example.org/bad>"\n---\n',
        "ontology/properties/worse.md": '---\ntype: property\nid: worse\ncomment: 나쁨\niri: "https://example.org/a{b}"\n---\n',
    })
    assert has_error(result, "bad.md", "listIri", "cannot expand")
    assert has_error(result, "worse.md", "iri", "cannot expand")


def test_validate_sees_overlay_errors(make_vault):
    root = make_vault()
    bad = '---\ntype: "[[Standard]]"\nid: bad\nsources: ["[[nowhere]]"]\n---\n'
    assert any("dangling link: nowhere" in e for e in validate(root, overlay={"entities/bad.md": bad}).errors)
    assert validate(root).errors == []

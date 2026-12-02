import unicodedata

import pytest
from rdflib import URIRef

from kg.conftest import write_files
from kg.explore import describe, find, graph, resolve, schema
from kg.rdf import KB
from kg.shapes import validate
from kg.sparql import ReadError, run_query, term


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
    for ref in ("SPARQL", "kb:sparql", "https://ontology-of-ontologies.example/sparql"):
        assert describe(kg, ref)["iri"] == "kb:sparql"


def test_describe_ambiguous_lists_candidates(rich_vault):
    write_files(rich_vault, {
        f"entities/{n}.md": f'---\ntype: "[[Standard]]"\nid: {n}\nlabel: Dup\nsources: ["[[src]]"]\n---\n' for n in ("d1", "d2")
    })
    with pytest.raises(ReadError) as info:
        describe(validate(rich_vault), "Dup")
    assert str(info.value).startswith("ambiguous 'Dup':")
    assert "kb:d1 (Dup, Standard)" in str(info.value) and "kb:d2 (Dup, Standard)" in str(info.value)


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


def entry(items, key, value):
    return next(item for item in items if item[key] == value)


def test_overview_lists_classes_with_counts(kg, rich_vault):
    classes = schema(kg, rich_vault)["classes"]
    standard = entry(classes, "iri", "kb:Standard")
    assert (standard["instances"], standard["comment"], standard["label"]) == (2, "표준 문서", "Standard")
    assert entry(classes, "iri", "kb:Reference")["superclasses"] == ["prov:Entity"]


def test_overview_declared_property_direction(kg, rich_vault):
    published = entry(schema(kg, rich_vault)["properties"], "key", "publishedBy")
    assert published["iri"] == "kb:publishedBy"
    assert published["kind"] == "owl:ObjectProperty"
    assert (published["domain"], published["range"]) == (["kb:Standard"], ["kb:Organization"])
    assert (published["uses"], published["values"]) == (1, "link")
    assert published["reads"] == "Standard —publishedBy→ Organization"


def test_overview_outside_iri_property(kg, rich_vault):
    overview = schema(kg, rich_vault)
    title = entry(overview["properties"], "key", "title")
    assert (title["iri"], title["comment"], title["uses"], title["values"]) == ("dcterms:title", "제목", 1, "literal")
    assert title["reads"] == "Reference —title→ literal"
    assert "dcterms:title" not in [u["iri"] for u in overview["undeclared"]]


def test_overview_reads_lists_every_most_specific_type(rich_vault):
    write_files(rich_vault, {
        "ontology/classes/Paper.md": '---\ntype: class\nid: Paper\ncomment: 논문\nsubClassOf: "[[Reference]]"\n---\n',
        "references/p1.md": '---\ntype: ["[[Reference]]", "[[Paper]]"]\nid: p1\ncites: ["[[sparql]]", "[[w3c]]"]\n---\n',
        "references/p2.md": '---\ntype: ["[[Reference]]", "[[Paper]]"]\nid: p2\ncites: "[[개념]]"\n---\n',
        "entities/org2.md": '---\ntype: "[[Organization]]"\nid: org2\nsources: ["[[src]]"]\ncites: "[[sparql]]"\n---\n',
    })
    cites = entry(schema(validate(rich_vault), rich_vault)["undeclared"], "iri", "kb:cites")
    assert cites["reads"] == "Paper | Organization —cites→ Standard | Organization"


def test_overview_reads_unlabeled_type_as_curie(rich_vault):
    write_files(rich_vault, {
        "entities/rel.md": '---\ntype: "[[Standard]]"\nid: rel\nsources: ["[[src]]"]\nrelatedTo: "[[Standard]]"\n---\n',
    })
    related = entry(schema(validate(rich_vault), rich_vault)["undeclared"], "iri", "kb:relatedTo")
    assert related["reads"] == "Standard —relatedTo→ owl:Class"


def test_title_matching_a_class_name(rich_vault):
    write_files(rich_vault, {"references/p.md": '---\ntype: "[[Reference]]"\nid: p\ntitle: Standard\n---\n'})
    kg = validate(rich_vault)
    with pytest.raises(ReadError, match=r"kb:Standard \(Standard, owl:Class\)"):
        describe(kg, "Standard")
    assert schema(kg, rich_vault, "Standard")["class"]["iri"] == "kb:Standard"
    assert first(find(kg, "sparql", type="Standard"))["iri"] == "kb:sparql"


def test_describe_names_reserved_predicates(kg):
    incoming = describe(kg, "kb:src")["incoming"]
    assert {i["predicate_label"] for i in incoming} == {"sources"}


def test_overview_undeclared_keys(kg, rich_vault):
    undeclared = schema(kg, rich_vault)["undeclared"]
    assert {"iri": "kb:buildsOn", "uses": 1, "values": "link", "example": "kb:sparql",
            "reads": "Standard —buildsOn→ Standard"} in undeclared
    assert entry(undeclared, "iri", "kb:url")["values"] == "literal"
    reserved = {"rdf:type", "rdfs:label", "rdfs:comment", "skos:altLabel", "prov:wasDerivedFrom",
                "rdfs:subClassOf", "rdfs:domain", "rdfs:range"}
    assert not reserved & {u["iri"] for u in undeclared}


def test_overview_reserved_and_examples(kg, rich_vault):
    overview = schema(kg, rich_vault)
    assert overview["reserved"]["sources"] == "prov:wasDerivedFrom"
    assert overview["examples"] == [{"file": "ontology/queries/q.rq", "question": "표준은?"}]
    assert overview["prefixes"]["kb"] == "https://ontology-of-ontologies.example/"
    assert overview["graph_errors"] == 0


def test_class_detail(kg, rich_vault):
    standard = schema(kg, rich_vault, "Standard")
    assert standard["class"]["iri"] == "kb:Standard"
    assert standard["class"]["instances"] == 2
    assert {"predicate": "kb:publishedBy", "label": "publishedBy", "uses": 1, "values": ["kb:Organization"]} in standard["outgoing"]
    assert {"predicate": "kb:buildsOn", "label": "buildsOn", "uses": 1, "from": ["kb:Standard"]} in standard["incoming"]
    organization = schema(kg, rich_vault, "Organization")
    assert {"predicate": "kb:publishedBy", "label": "publishedBy", "uses": 1, "from": ["kb:Standard"]} in organization["incoming"]
    reference = schema(kg, rich_vault, "kb:Reference")
    assert {"predicate": "kb:url", "label": "url", "uses": 1, "values": ["xsd:anyURI"]} in reference["outgoing"]
    assert reference["class"]["superclasses"] == ["prov:Entity"]


def test_class_detail_lists_subclasses(rich_vault):
    write_files(rich_vault, {
        "ontology/classes/Recommendation.md": '---\ntype: class\nid: Recommendation\ncomment: 권고안\nsubClassOf: "[[Standard]]"\n---\n',
    })
    assert schema(validate(rich_vault), rich_vault, "Standard")["class"]["subclasses"] == ["kb:Recommendation"]


def test_class_detail_rejects_non_class(kg, rich_vault):
    with pytest.raises(ReadError, match="^'kb:sparql' is not a class$"):
        schema(kg, rich_vault, "kb:sparql")


def test_describe_keeps_every_value_of_a_source_fact(rich_vault):
    write_files(rich_vault, {
        "ontology/properties/authors.md": '---\ntype: property\nid: authors\ncomment: 저자\niri: "dcterms:creator"\n---\n',
        "references/src.md": '---\ntype: "[[Reference]]"\nid: src\ntitle: "Source Title"\nauthors: ["A", "B", "C"]\n---\n',
    })
    facts = describe(validate(rich_vault), "kb:sparql")["sources"][0]["facts"]
    assert facts["dcterms:creator"] == ["A", "B", "C"]
    assert facts["dcterms:title"] == "Source Title"


def test_find_type_must_be_a_class(kg):
    with pytest.raises(ReadError, match="^'kb:sparql' is not a class$"):
        find(kg, "sparql", type="kb:sparql")
    with pytest.raises(ReadError, match="^'SPARQL' is not a class$"):
        find(kg, "sparql", type="SPARQL")


def test_graph_neighbourhood_labels_arcs(kg):
    text = graph(kg, "sparql")["mermaid"]
    assert text.startswith("flowchart LR\n")
    assert '    n0["SPARQL (Standard)"]' in text
    assert '    n0 -->|"publishedBy"| ' in text
    assert '|"buildsOn"|' in text and '|"sources"|' in text
    assert "W3C (Organization)" in text
    assert "rdf:type" not in text and "|type|" not in text and "example.org" not in text
    assert text.count("Source Title") == 1 and '["Source Title (Reference)"]' in text


def test_graph_depth_two_reaches_further(kg):
    assert "개념" not in graph(kg, "w3c")["mermaid"]
    assert "개념" in graph(kg, "w3c", depth=2)["mermaid"]


def test_graph_limit_truncates(kg):
    result = graph(kg, "sparql", limit=1)
    assert (result["edges"], result["truncated"]) == (1, True)
    assert "    %% truncated: shown 1 of " in result["mermaid"]


def test_graph_whole(kg):
    result = graph(kg)
    # publishedBy 1 · buildsOn 1 · sources 3 (sparql·w3c·개념 → src)
    assert (result["edges"], result["truncated"]) == (5, False)
    assert '|"publishedBy"|' in result["mermaid"]


def test_graph_isolated_node(rich_vault):
    write_files(rich_vault, {"entities/lone.md": '---\ntype: "[[Standard]]"\nid: lone\nnote: "only a literal"\n---\n'})
    result = graph(validate(rich_vault), "lone")
    assert (result["nodes"], result["edges"]) == (1, 0)
    assert '    n0["lone (Standard)"]' in result["mermaid"]


def test_graph_escapes_quotes(rich_vault):
    write_files(rich_vault, {"entities/q.md": '---\ntype: "[[Standard]]"\nid: q\nlabel: \'Say "hi" 안녕\'\n---\n'})
    assert 'Say #34;hi#34; 안녕' in graph(validate(rich_vault), "q")["mermaid"]


def test_graph_bad_input(kg):
    with pytest.raises(ReadError, match="^depth must be at least 1$"):
        graph(kg, "sparql", depth=0)
    with pytest.raises(ReadError, match="^no match for"):
        graph(kg, "zzz")


def test_graph_encodes_mermaid_syntax_in_labels(rich_vault):
    write_files(rich_vault, {
        "entities/b.md": '---\ntype: "[[Standard]]"\nid: b\nlabel: "<em>x</em> #quot; %%y `md`"\n---\n',
        "entities/a.md": '---\ntype: "[[Standard]]"\nid: a\n"uses|with]": "[[b]]"\n---\n',
    })
    text = graph(validate(rich_vault), "a")["mermaid"]
    assert '-->|"uses#124;with#93;"|' in text
    assert "#60;em#62;x#60;/em#62; #35;quot; #37;#37;y #96;md#96;" in text


def test_graph_truncation_keeps_ref_connected(rich_vault):
    write_files(rich_vault, {
        "entities/b.md": '---\ntype: "[[Standard]]"\nid: b\n---\n',
        "entities/a.md": '---\ntype: "[[Standard]]"\nid: a\nrel: "[[b]]"\n---\n',
        "entities/z.md": '---\ntype: "[[Standard]]"\nid: z\nrel: "[[b]]"\n---\n',
    })
    result = graph(validate(rich_vault), "z", depth=2, limit=1)
    assert result["truncated"] is True
    assert '    n0 -->|"rel"| n1' in result["mermaid"]


def test_graph_empty_ref_is_an_error(rich_vault):
    with pytest.raises(ReadError, match="no match for ''"):
        graph(validate(rich_vault), "")


TTL_PREFIXES = (
    "@prefix kb: <https://ontology-of-ontologies.example/> .\n"
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
)


def test_graph_skips_schema_axioms_keeps_instance_links(rich_vault):
    write_files(rich_vault, {
        "ontology/extra.ttl": TTL_PREFIXES + (
            "kb:Standard owl:disjointWith kb:Organization .\n"
            "kb:w3c owl:sameAs <https://example.org/w3c> .\n"
        ),
        "ontology/properties/seeAlso.md": '---\ntype: property\nid: seeAlso\ncomment: 관련\niri: "rdfs:seeAlso"\n---\n',
        "entities/a.md": '---\ntype: "[[Standard]]"\nid: a\nseeAlso: "[[w3c]]"\n---\n',
    })
    text = graph(validate(rich_vault))["mermaid"]
    assert "disjointWith" not in text
    assert '|"sameAs"|' in text
    assert '|"seeAlso"|' in text


def test_graph_ignores_blank_node_types(rich_vault):
    write_files(rich_vault, {"ontology/extra.ttl": TTL_PREFIXES + "kb:sparql a [ a owl:Restriction ] .\n"})
    assert 'n0["SPARQL (Standard)"]' in graph(validate(rich_vault), "sparql")["mermaid"]


def test_graph_falls_back_to_full_iri_for_empty_local_names(rich_vault):
    write_files(rich_vault, {
        "ontology/extra.ttl": TTL_PREFIXES + "kb:sparql <https://example.org/rel/> <https://example.org/thing/> .\n",
    })
    text = graph(validate(rich_vault), "sparql")["mermaid"]
    assert '|"https://example.org/rel/"|' in text
    assert '["https://example.org/thing/"]' in text


def test_graph_limit_is_capped_at_mermaid_max_edges(rich_vault):
    small = graph(validate(rich_vault), limit=1000)
    assert small["truncated"] is False
    links = "".join(f"kb:hub kb:rel kb:o{i} .\n" for i in range(501))
    write_files(rich_vault, {"ontology/extra.ttl": TTL_PREFIXES + links})
    big = graph(validate(rich_vault), "kb:hub", limit=1000)
    assert big["edges"] == 500
    assert big["truncated"] is True
    assert "%% truncated: shown 500 of 501 arcs" in big["mermaid"]


def test_describe_comment_of_outside_iri_property(rich_vault):
    assert describe(validate(rich_vault), "title")["comment"] == "제목"


def test_printed_iris_read_back(rich_vault):
    write_files(rich_vault, {
        "ontology/extra.ttl": TTL_PREFIXES + "@prefix foaf: <http://xmlns.com/foaf/0.1/> .\n"
        "kb:sparql foaf:homepage <https://example.org/sparql> ; <urn:example:homepage> kb:w3c ;\n"
        "    <https://ontology-of-ontologies.example/topic.> kb:w3c .\n",
        "entities/spaced.md": '---\ntype: "[[Standard]]"\nid: spaced\n"has space": "[[w3c]]"\n---\n',
    })
    kg = validate(rich_vault)
    printed = {}
    for subject in (KB.sparql, KB.spaced):
        for s, p, o in kg.graph.triples((subject, None, None)):
            printed |= {node: term(kg.graph, node) for node in (s, p, o) if isinstance(node, URIRef)}
    assert printed[KB["개념"]] == "kb:개념"
    assert printed[URIRef("urn:example:homepage")] == "<urn:example:homepage>"
    assert printed[KB["topic."]] == "<https://ontology-of-ontologies.example/topic.>"
    assert printed[KB["has%20space"]] == "<https://ontology-of-ontologies.example/has%20space>"
    for node, token in printed.items():
        assert resolve(kg, token) == node
        rows = run_query(kg.graph, f"SELECT ?x WHERE {{ VALUES ?x {{ {token} }} }}")["rows"]
        assert rows == [{"x": token}]


def test_describe_keeps_an_empty_comment(rich_vault):
    write_files(rich_vault, {"ontology/extra.ttl": TTL_PREFIXES + 'kb:loose rdfs:comment "" .\n'})
    assert describe(validate(rich_vault), "kb:loose")["comment"] == ""


LISTED = {
    "ontology/properties/authors.md": (
        '---\ntype: property\nid: authors\ncomment: 저자\niri: "dcterms:creator"\nlistIri: "bibo:authorList"\n---\n'
    ),
    "references/src.md": '---\ntype: "[[Reference]]"\nid: src\ntitle: "Source Title"\nauthors: ["Zed", "Kok", "Abe", "Kok"]\n---\n',
    "ontology/properties/steps.md": '---\ntype: property\nid: steps\ncomment: 단계\nlistIri: "kb:stepList"\n---\n',
    "entities/w3c.md": '---\ntype: "[[Organization]]"\nid: w3c\nlabel: W3C\nsteps: ["[[sparql]]", "[[개념]]"]\nsources: ["[[src]]"]\n---\n',
}


def test_describe_lists_values_in_note_order(rich_vault):
    kg = validate(write_files(rich_vault, LISTED))
    outgoing = describe(kg, "kb:src")["outgoing"]
    assert [f["value"] for f in outgoing if f["predicate"] == "dcterms:creator"] == ["Zed", "Kok", "Abe", "Kok"]
    assert not [f for f in outgoing if f["predicate"] == "bibo:authorList" or f["value"].startswith("_:")]
    facts = describe(kg, "kb:sparql")["sources"][0]["facts"]
    assert facts["dcterms:creator"] == ["Zed", "Kok", "Abe", "Kok"]
    steps = [f["value"] for f in describe(kg, "kb:w3c")["outgoing"] if f["predicate"] == "kb:steps"]
    assert steps == ["kb:sparql", "kb:개념"]


def test_overview_shows_list_and_hides_its_members(rich_vault):
    kg = validate(write_files(rich_vault, LISTED))
    overview = schema(kg, rich_vault)
    assert entry(overview["properties"], "key", "authors")["list"] == "bibo:authorList"
    assert "list" not in entry(overview["properties"], "key", "publishedBy")
    printed = {u["iri"] for u in overview["undeclared"]}
    assert not printed & {"bibo:authorList", "kb:stepList", "rdf:_1", "rdf:_4"}


def test_graph_never_draws_the_list(rich_vault):
    text = graph(validate(write_files(rich_vault, LISTED)))["mermaid"]
    assert "stepList" not in text and "_1" not in text
    assert "steps" in text


def test_describe_incoming_hides_seq_membership(rich_vault):
    kg = validate(write_files(rich_vault, LISTED))
    incoming = describe(kg, "kb:sparql", limit=1)["incoming"]
    assert [(i["subject"], i["predicate"]) for i in incoming] == [("kb:w3c", "kb:steps")]


def test_describe_seq_from_turtle(rich_vault):
    write_files(rich_vault, {
        **LISTED,
        "ontology/extra.ttl": TTL_PREFIXES + "@prefix bibo: <http://purl.org/ontology/bibo/> .\n"
        "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n@prefix dcterms: <http://purl.org/dc/terms/> .\n"
        'kb:sparql bibo:authorList [ a rdf:Seq ; rdf:_1 "A" ; rdf:_2 "A" ] .\n'
        'kb:w3c dcterms:creator "X" ; bibo:authorList [ rdf:_1 "Y" ] .\n'
        'kb:개념 dcterms:creator "B" ; bibo:authorList [ a rdf:Seq ; rdf:_2 "B" ; rdf:_0 "zero" ; rdf:_note "n" ;\n'
        '    <http://www.w3.org/1999/02/22-rdf-syntax-ns#_²> "sup" ] ; rdf:_flag "1" .\n',
    })
    kg = validate(rich_vault)
    sparql = describe(kg, "kb:sparql")["outgoing"]
    assert [f["value"] for f in sparql if f["predicate"] == "bibo:authorList"] == ["A", "A"]
    assert not [f for f in sparql if f["value"].startswith("_:")]
    w3c = describe(kg, "kb:w3c")["outgoing"]
    assert [f["value"] for f in w3c if f["predicate"] == "dcterms:creator"] == ["X"]
    concept = describe(kg, "kb:개념")["outgoing"]
    assert [f["value"] for f in concept if f["predicate"] == "dcterms:creator"] == ["B"]
    assert "rdf:_flag" in {u["iri"] for u in schema(kg, rich_vault)["undeclared"]}


def test_unused_list_iri_reads_back(rich_vault):
    write_files(rich_vault, {
        "ontology/properties/editors.md": '---\ntype: property\nid: editors\ncomment: 편집자\nlistIri: "bibo:editorList"\n---\n',
    })
    kg = validate(rich_vault)
    assert entry(schema(kg, rich_vault)["properties"], "key", "editors")["list"] == "bibo:editorList"
    assert resolve(kg, "bibo:editorList") == URIRef("http://purl.org/ontology/bibo/editorList")

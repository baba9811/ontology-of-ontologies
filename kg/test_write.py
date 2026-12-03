import pytest

from kg.write import Change, WriteError, find_sensitive, propose


@pytest.mark.parametrize("text, name", [
    ("mail a.b@example.org", "email address"),
    ("010-1234-5678", "phone number"),
    ("+82 10 1234 5678", "phone number"),
    ("900101-1234567", "resident registration number"),
    ("4111 1111 1111 1111", "card number"),
    ("AKIA" + "ABCDEFGHIJKLMNOP", "access key"),
    ("ghp_" + "a" * 36, "access key"),
    ("-----BEGIN RSA PRIVATE KEY-----", "private key"),
    ("api_key = abc123", "credential assignment"),
    ("password: hunter2", "credential assignment"),
])
def test_sensitive_found(text, name):
    assert find_sensitive(text) == [name]


@pytest.mark.parametrize("text", [
    "https://medium.com/@author/post",
    "https://doi.org/10.1145/3366423.3380125",
    "2017",
    "arXiv:2402.12345",
    "2026-12-03",
    "ISBN 978-3-16-148410-0",
    "token-level evaluation",
    "pp. 1234-5678",
    "https://ceur-ws.org/Vol-4335/paper3.pdf",
])
def test_sensitive_false_positives(text):
    assert find_sensitive(text) == []


def text(root, rel):
    return (root / rel).read_text(encoding="utf-8")


def refused(root, *changes) -> list[str]:
    with pytest.raises(WriteError) as info:
        propose(root, list(changes))
    return info.value.problems


def test_create_entity_text(rich_vault):
    p = propose(rich_vault, [Change(note="owl", create="entity", set={"type": "[[Standard]]", "label": "OWL"},
                                    source="[[src]]", body="근거: [Source Title](../references/src.md)  ")])
    assert p.texts == {"entities/owl.md": (
        '---\ntype: "[[Standard]]"\nid: "owl"\nlabel: "OWL"\nsources:\n  - "[[src]]"\n---\n\n'
        "근거: [Source Title](../references/src.md)\n"
    )}
    assert p.originals == {"entities/owl.md": None}


def test_create_class_and_reference(rich_vault):
    (rich_vault / "references/standards").mkdir(parents=True)
    p = propose(rich_vault, [
        Change(note="Tool", create="class", set={"comment": "소프트웨어 도구"}),
        Change(note="new-ref", create="reference", group="standards", set={"title": "T", "url": "https://x.org"}),
    ])
    assert p.texts["ontology/classes/Tool.md"] == '---\ntype: "class"\nid: "Tool"\ncomment: "소프트웨어 도구"\n---\n'
    assert p.texts["references/standards/new-ref.md"].startswith(
        '---\ntype: "[[Reference]]"\nid: "new-ref"\ntitle: "T"\nurl: "https://x.org"\n---\n'
    )


def test_update_adds_key_and_keeps_other_lines(rich_vault):
    p = propose(rich_vault, [Change(note="개념", add={"publishedBy": ["[[w3c]]"]}, source="[[src]]")])
    assert p.texts == {"entities/개념.md": (
        '---\ntype: "[[Standard]]"\nid: 개념\nsources: ["[[src]]"]\npublishedBy:\n  - "[[w3c]]"\n---\n'
    )}
    assert p.originals["entities/개념.md"] == text(rich_vault, "entities/개념.md")


def test_add_inserts_sorted_into_sorted_list_and_skips_present(rich_vault):
    p = propose(rich_vault, [Change(note="sparql", add={"aliases": ["RDF Query", "sparql query language"]},
                                    source="[[src]]")])
    assert 'aliases:\n  - "RDF Query"\n  - "SPARQL Query Language"\n' in p.texts["entities/sparql.md"]


def test_add_appends_to_unsorted_list(rich_vault):
    (rich_vault / "entities/w3c.md").write_text(
        '---\ntype: "[[Organization]]"\nid: w3c\naliases: ["Zeta", "Alpha"]\nsources: ["[[src]]"]\n---\n', encoding="utf-8")
    p = propose(rich_vault, [Change(note="w3c", add={"aliases": ["Beta"]}, source="[[src]]")])
    assert 'aliases:\n  - "Zeta"\n  - "Alpha"\n  - "Beta"\n' in p.texts["entities/w3c.md"]


def test_remove_value_by_link_target(rich_vault):
    p = propose(rich_vault, [Change(note="sparql", remove={"publishedBy": ["[[W3C]]"]})])
    assert "publishedBy" not in p.texts["entities/sparql.md"]
    assert 'buildsOn: "[[개념]]"' in p.texts["entities/sparql.md"]


def test_remove_missing_value_lists_current(rich_vault):
    (problem,) = refused(rich_vault, Change(note="sparql", remove={"publishedBy": ["[[개념]]"]}))
    assert "[[w3c]]" in problem


def test_body_replaced_on_update(rich_vault):
    p = propose(rich_vault, [Change(note="w3c", body="새 본문")])
    assert p.texts["entities/w3c.md"].endswith("---\n\n새 본문\n")


@pytest.mark.parametrize("change, fragment", [
    (Change(note="w3c", set={"id": "x"}, source="[[src]]"), "id"),
    (Change(note="Bad Name", create="entity", set={"type": "[[Standard]]"}, source="[[src]]"), "name"),
    (Change(note="new-ref", create="reference", group="nope", set={"title": "T"}), "group"),
    (Change(note="w3c", set={"label": "W3C Consortium"}), "source"),
    (Change(note="w3c", set={"type": []}, source="[[src]]"), "type"),
    (Change(note="w3c", add={"type": ["[[Reference]]"]}, source="[[src]]"), "Reference"),
    (Change(note="Standard", set={"type": "property"}), "type"),
    (Change(note="w3c", create="entity", set={"type": "[[Organization]]"}, source="[[src]]"), "exists"),
    (Change(note="nowhere", set={"label": "x"}, source="[[src]]"), "no note"),
    (Change(note="new-thing", create="entity", set={"label": "x"}, source="[[src]]"), "type"),
    (Change(note="w3c", remove={"nokey": ["x"]}), "nokey"),
])
def test_refusals(rich_vault, change, fragment):
    assert any(fragment in problem for problem in refused(rich_vault, change))


def test_same_note_twice_refused(rich_vault):
    problems = refused(rich_vault, Change(note="w3c", set={"label": "a"}, source="[[src]]"),
                       Change(note="[[W3C]]", set={"label": "b"}, source="[[src]]"))
    assert any("twice" in problem for problem in problems)


def test_templates_note_not_writable(rich_vault):
    (rich_vault / "templates").mkdir()
    (rich_vault / "templates/entity-note.md").write_text('---\ntype: ""\n---\n', encoding="utf-8")
    assert refused(rich_vault, Change(note="entity-note", set={"comment": "x"}))


def test_all_problems_reported_at_once(rich_vault):
    problems = refused(rich_vault, Change(note="w3c", set={"id": "x"}), Change(note="Bad Name", create="class"))
    assert len(problems) >= 2

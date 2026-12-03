import os

import pytest

import kg.write
from kg.shapes import validate
from kg.write import Change, Proposal, WriteError, check, find_sensitive, propose, write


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


# ---- check: 겹친 볼트 전체 검사 ----

REF = {"title": "New Source", "url": "https://new.example.org/", "tier": "primary", "verified": True,
       "checked": "2026-12-03"}


def check_refused(root, *changes) -> str:
    with pytest.raises(WriteError) as info:
        check(root, list(changes))
    return str(info.value)


def test_duplicate_same_kind_refused(rich_vault):
    error = check_refused(rich_vault, Change(note="sparql-2", create="entity",
                                             set={"type": "[[Standard]]", "label": "SPARQL"}, source="[[src]]"))
    assert "entities/sparql.md" in error


def test_duplicate_within_one_set_refused(rich_vault):
    error = check_refused(
        rich_vault,
        Change(note="aa-one", create="entity", set={"type": "[[Standard]]", "label": "Same"}, source="[[src]]"),
        Change(note="aa-two", create="entity", set={"type": "[[Standard]]", "label": "same"}, source="[[src]]"),
    )
    assert "aa-one" in error and "aa-two" in error


def test_duplicate_other_kind_is_similar(rich_vault):
    p = check(rich_vault, [Change(note="source-title-tool", create="entity",
                                  set={"type": "[[Standard]]", "label": "Source Title"}, source="[[src]]")])
    assert {"note": "references/src.md", "label": "Source Title", "matched": "title"} in p.similar


def test_reference_duplicate_by_url(rich_vault):
    (rich_vault / "references/standards").mkdir(parents=True)
    error = check_refused(rich_vault, Change(note="src-copy", create="reference", group="standards",
                                             set={**REF, "url": "http://www.example.org/src/"}))
    assert "references/src.md" in error


def test_reference_properties_checked(rich_vault):
    (rich_vault / "references/standards").mkdir(parents=True)
    error = check_refused(rich_vault, Change(note="new-source", create="reference", group="standards",
                                             set={k: v for k, v in REF.items() if k != "tier"}))
    assert "missing property 'tier'" in error


def test_sensitive_value_refused_without_echo(rich_vault):
    error = check_refused(rich_vault, Change(note="w3c", add={"aliases": ["a.b@example.org"]}, source="[[src]]"))
    assert "email address" in error and "a.b@example.org" not in error


def test_body_wikilink_and_broken_link(rich_vault):
    error = check_refused(rich_vault, Change(note="w3c", body="See [[sparql]] and [x](../entities/gone.md)"))
    assert "wikilink" in error and "gone.md" in error


def test_body_link_to_note_created_in_same_set(rich_vault):
    check(rich_vault, [
        Change(note="new-thing", create="entity", set={"type": "[[Standard]]"}, source="[[src]]"),
        Change(note="w3c", body="[new](new-thing.md)"),
    ])


def test_type_link_must_be_class(rich_vault):
    error = check_refused(rich_vault, Change(note="new-thing", create="entity", set={"type": "[[w3c]]"},
                                             source="[[src]]"))
    assert "not a class" in error


def test_graph_error_refused(rich_vault):
    error = check_refused(rich_vault, Change(note="w3c", set={"publishedBy": "[[nowhere]]"}, source="[[src]]"))
    assert "dangling link: nowhere" in error


def test_example_query_breakage_refused(rich_vault):
    error = check_refused(
        rich_vault,
        Change(note="sparql", set={"type": "[[Organization]]"}, source="[[src]]"),
        Change(note="개념", set={"type": "[[Organization]]"}, source="[[src]]"),
    )
    assert "returns no rows" in error


def test_new_class_and_entity_in_one_set(rich_vault):
    p = check(rich_vault, [
        Change(note="Tool", create="class", set={"comment": "도구"}),
        Change(note="rdf-tool", create="entity", set={"type": "[[Tool]]"}, source="[[src]]"),
    ])
    assert set(p.texts) == {"ontology/classes/Tool.md", "entities/rdf-tool.md"}


def test_warnings_mention_touched_notes(rich_vault):
    p = check(rich_vault, [Change(note="w3c", set={"foundedIn": 1994}, source="[[src]]")])
    assert any("foundedIn" in w for w in p.warnings)


# ---- write: 잠금 아래 전부 쓰거나 전부 거부 ----

OWL = Change(note="owl", create="entity", set={"type": "[[Standard]]", "label": "OWL"}, source="[[src]]")
W3C_LABEL = Change(note="w3c", set={"label": "World Wide Web Consortium"}, source="[[src]]")


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_dry_run_writes_nothing(rich_vault):
    before = snapshot(rich_vault)
    result = write(rich_vault, [OWL, W3C_LABEL], dry_run=True)
    assert result["dry_run"] is True
    assert result["created"] == ["entities/owl.md"] and result["updated"] == ["entities/w3c.md"]
    assert "--- /dev/null\n+++ b/entities/owl.md" in result["diff"]
    assert '-label: W3C\n+label: "World Wide Web Consortium"' in result["diff"]
    assert snapshot(rich_vault) == before


def test_write_creates_and_updates(rich_vault):
    result = write(rich_vault, [OWL, W3C_LABEL])
    assert result["dry_run"] is False
    assert (rich_vault / "entities/owl.md").read_text(encoding="utf-8").startswith('---\ntype: "[[Standard]]"')
    assert 'label: "World Wide Web Consortium"' in (rich_vault / "entities/w3c.md").read_text(encoding="utf-8")
    assert oct((rich_vault / "entities/owl.md").stat().st_mode & 0o777) == "0o644"
    assert validate(rich_vault).errors == []
    assert not list(rich_vault.rglob("*.tmp"))


def test_refusal_leaves_disk_untouched(rich_vault):
    before = snapshot(rich_vault)
    with pytest.raises(WriteError):
        write(rich_vault, [OWL, Change(note="w3c", set={"publishedBy": "[[nowhere]]"}, source="[[src]]")])
    assert snapshot(rich_vault) == before


def test_changed_since_read_refused(rich_vault, monkeypatch):
    stale = Proposal({"entities/w3c.md": "---\nid: w3c\n---\n"}, {"entities/w3c.md": "old text"})
    monkeypatch.setattr(kg.write, "check", lambda root, changes: stale)
    before = snapshot(rich_vault)
    with pytest.raises(WriteError, match="changed since read"):
        write(rich_vault, [W3C_LABEL])
    assert snapshot(rich_vault) == before


def test_failed_replace_rolls_back(rich_vault, monkeypatch):
    before = snapshot(rich_vault)
    real, calls = os.replace, []

    def flaky(src, dst):
        calls.append(dst)
        if len(calls) == 1:  # w3c 교체 — owl 생성은 os.link 라 이미 끝남
            raise OSError("disk full")
        real(src, dst)

    monkeypatch.setattr(kg.write.os, "replace", flaky)
    with pytest.raises(OSError):
        write(rich_vault, [OWL, W3C_LABEL])
    monkeypatch.undo()
    assert snapshot(rich_vault) == before


# ---- 경로 이탈·원자성·값 비교·민감 정보 보강 ----


@pytest.mark.parametrize("group", ["..", ".", ".drafts", "Standards", "linked"])
def test_reference_group_must_be_a_real_folder(rich_vault, tmp_path_factory, group):
    (rich_vault / "references/standards").mkdir(parents=True)
    (rich_vault / "references/.drafts").mkdir()
    (rich_vault / "references/linked").symlink_to(tmp_path_factory.mktemp("outside"), target_is_directory=True)
    problems = refused(rich_vault, Change(note="new-source", create="reference", group=group, set=REF))
    assert any("group must be" in p for p in problems)


@pytest.mark.parametrize("name", ["../가", "a/가"])
def test_entity_name_with_path_refused(rich_vault, name):
    problems = refused(rich_vault, Change(note=name, create="entity", set={"type": "[[Standard]]"},
                                          source="[[src]]"))
    assert any("name must be" in p for p in problems)


def test_folder_symlinked_outside_refused(rich_vault, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    (rich_vault / "ontology/classes").rename(outside / "classes")
    (rich_vault / "ontology/classes").symlink_to(outside / "classes", target_is_directory=True)
    problems = refused(rich_vault, Change(note="Tool", create="class", set={"comment": "도구"}))
    assert any("outside the vault" in p for p in problems)


@pytest.mark.parametrize("change", [
    Change(note="w3c", remove={"ID": ["w3c"]}),
    Change(note="w3c", add={"Id": ["other"]}, source="[[src]]"),
    Change(note="owl", create="entity", set={"type": "[[Standard]]"}, add={"id": ["x"]}, source="[[src]]"),
])
def test_id_never_changes_in_any_spelling(rich_vault, change):
    assert any("id never changes" in p for p in refused(rich_vault, change))


def test_entity_type_resolving_to_reference_refused(rich_vault):
    error = check_refused(rich_vault, Change(note="w3c", set={"type": "[[ontology/classes/Reference]]"},
                                             source="[[src]]"))
    assert "Reference" in error


def test_sources_need_a_link(rich_vault):
    problems = refused(rich_vault, Change(note="w3c", set={"sources": [None]}))
    assert any("at least one source" in p for p in problems)


def test_crlf_note_refused(rich_vault):
    (rich_vault / "entities/w3c.md").write_bytes(
        b'---\r\ntype: "[[Organization]]"\r\nid: w3c\r\nlabel: W3C\r\nsources: ["[[src]]"]\r\n---\r\n')
    assert any("line endings" in p for p in refused(rich_vault, W3C_LABEL))


def test_iso_date_string_written_as_date(rich_vault):
    p = propose(rich_vault, [Change(note="src", set={"checked": "2026-12-03"})])
    assert "\nchecked: 2026-12-03\n" in p.texts["references/src.md"]


def test_values_compare_by_type(rich_vault):
    (rich_vault / "entities/w3c.md").write_text(
        '---\ntype: "[[Organization]]"\nid: w3c\nversions: [1.1]\nflag: true\nsources: ["[[src]]"]\n---\n',
        encoding="utf-8")
    p = propose(rich_vault, [Change(note="w3c", add={"versions": ["1.1"]}, set={"flag": 1}, source="[[src]]")])
    assert '  - "1.1"\n' in p.texts["entities/w3c.md"] and "\nflag: 1\n" in p.texts["entities/w3c.md"]


@pytest.mark.parametrize("change", [
    Change(note="w3c", set={"password": "demo123"}, source="[[src]]"),
    Change(note="w3c", set={"number": 4111111111111111}, source="[[src]]"),
    Change(note="w3c", set={"contact": {"email": "a.b@example.org"}}, source="[[src]]"),
    Change(note="w3c", add={"contacts": [{"note": "a.b@example.org"}]}, source="[[src]]"),
])
def test_sensitive_key_value_and_number(rich_vault, change):
    assert "looks like personal data" in check_refused(rich_vault, change)


def test_sensitive_refusal_comes_before_messages_that_echo_values(rich_vault):
    error = check_refused(rich_vault, Change(note="w3c", set={"aliases": ["a.b@example.org"]},
                                             remove={"aliases": ["gone"]}, source="[[src]]"))
    assert "email address" in error and "a.b@example.org" not in error


def test_duplicate_checked_against_names_after_the_set(rich_vault):
    error = check_refused(
        rich_vault,
        Change(note="w3c", set={"label": "Fresh Label"}, source="[[src]]"),
        Change(note="fresh", create="entity", set={"type": "[[Organization]]", "label": "Fresh Label"},
               source="[[src]]"),
    )
    assert "entities/w3c.md" in error


@pytest.mark.parametrize("body", ['[x](../entities/gone.md "caption")', "[x](../entities)"])
def test_body_link_with_title_or_to_folder(rich_vault, body):
    assert "points to no file" in check_refused(rich_vault, Change(note="w3c", body=body))


SPARQL_LABEL = Change(note="sparql", set={"label": "SPARQL 1.1"}, source="[[src]]")


def test_staging_failure_replaces_nothing(rich_vault, monkeypatch):
    before = snapshot(rich_vault)
    inode = (rich_vault / "entities/sparql.md").stat().st_ino
    real, calls = kg.write.tempfile.mkstemp, []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise OSError(28, "No space left on device")
        return real(*args, **kwargs)

    monkeypatch.setattr(kg.write.tempfile, "mkstemp", flaky)
    with pytest.raises(OSError):
        write(rich_vault, [SPARQL_LABEL, W3C_LABEL])
    monkeypatch.undo()
    assert snapshot(rich_vault) == before
    assert (rich_vault / "entities/sparql.md").stat().st_ino == inode


def test_failed_publish_restores_original_files(rich_vault, monkeypatch):
    before = snapshot(rich_vault)
    inode = (rich_vault / "entities/sparql.md").stat().st_ino
    real, calls = os.replace, []

    def flaky(src, dst):
        calls.append(dst)
        if len(calls) == 2:
            raise OSError("disk full")
        real(src, dst)

    monkeypatch.setattr(kg.write.os, "replace", flaky)
    with pytest.raises(OSError):
        write(rich_vault, [SPARQL_LABEL, W3C_LABEL])
    monkeypatch.undo()
    assert snapshot(rich_vault) == before
    assert (rich_vault / "entities/sparql.md").stat().st_ino == inode


def test_edit_during_staging_is_not_overwritten(rich_vault, monkeypatch):
    real, edited = os.chmod, []

    def editor_saves(path, mode):
        if not edited:
            edited.append(1)
            (rich_vault / "entities/owl.md").write_text("editor's note\n", encoding="utf-8")
            (rich_vault / "entities/w3c.md").write_text("editor's w3c\n", encoding="utf-8")
        real(path, mode)

    monkeypatch.setattr(kg.write.os, "chmod", editor_saves)
    with pytest.raises(WriteError, match="changed since read"):
        write(rich_vault, [OWL, W3C_LABEL])
    monkeypatch.undo()
    assert (rich_vault / "entities/owl.md").read_text(encoding="utf-8") == "editor's note\n"
    assert (rich_vault / "entities/w3c.md").read_text(encoding="utf-8") == "editor's w3c\n"
    assert not [p for p in rich_vault.rglob(".kg-write-*")]

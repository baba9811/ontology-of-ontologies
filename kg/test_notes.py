import subprocess
from pathlib import Path

import pytest
import yaml

from kg.notes import (
    DELETE,
    LinkRef,
    join_note,
    load_vault,
    parse_link,
    patch_front_matter,
    read_front_matter,
    split_note,
)


def write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def note(vault, rel):
    return next(n for n in vault.notes if n.path == rel)


@pytest.mark.parametrize(
    "value, expected",
    [
        ("[[sparql]]", LinkRef("sparql", False)),
        ("[[sparql|SPARQL]]", LinkRef("sparql", False)),
        ("[[sparql#Intro]]", LinkRef("sparql", False)),
        ("[[sparql.md]]", LinkRef("sparql", False)),
        ("[[entities/sparql]]", LinkRef("entities/sparql", False)),
        ("[S](../entities/sparql.md)", LinkRef("../entities/sparql.md", True)),
        ("[개](%EA%B0%9C.md)", LinkRef("개.md", True)),
        ("[a](<a b.md>)", LinkRef("a b.md", True)),
        ("[W](https://www.w3.org/)", None),
        ("plain", None),
        ("see [[x]] here", None),
        (42, None),
    ],
)
def test_parse_link_forms(value, expected):
    assert parse_link(value) == expected


def test_kinds(tmp_path):
    write(tmp_path, "ontology/classes/Standard.md", "---\ntype: class\n---\n")
    write(tmp_path, "ontology/properties/publishedBy.md", "---\ntype: property\n---\n")
    write(tmp_path, "entities/sparql.md", '---\ntype: "[[Standard]]"\n---\n')
    write(tmp_path, "notes/study.md", "---\ntags: [x]\n---\n")
    write(tmp_path, "notes/empty-type.md", '---\ntype: ""\n---\n')
    write(tmp_path, "templates/x.md", "---\ntype: class\n---\n")
    vault = load_vault(tmp_path)
    assert vault.errors == []
    kinds = {n.path: n.kind for n in vault.notes}
    assert kinds == {
        "ontology/classes/Standard.md": "class",
        "ontology/properties/publishedBy.md": "property",
        "entities/sparql.md": "entity",
        "notes/study.md": None,
        "notes/empty-type.md": None,
        "templates/x.md": None,
    }
    assert [n.path for n in vault.graph_notes()] == [
        "entities/sparql.md",
        "ontology/classes/Standard.md",
        "ontology/properties/publishedBy.md",
    ]


def test_front_matter_edge_cases(tmp_path):
    assert read_front_matter("no front matter\n") == "no YAML front matter"
    assert read_front_matter("---\n---\n") == {}
    write(tmp_path, "a.md", "just text\n")
    write(tmp_path, "b.md", "---\n---\n")
    write(tmp_path, "c.md", "---\ntype: class\n---")
    write(tmp_path, "d.md", "---\ntype: [unclosed\n---\n")
    vault = load_vault(tmp_path)
    assert note(vault, "a.md").front == {}
    assert note(vault, "b.md").front == {}
    assert note(vault, "c.md").kind == "class"
    assert len(vault.errors) == 1
    assert vault.errors[0].startswith("d.md: invalid YAML front matter")


def test_duplicate_names_ignoring_case(tmp_path):
    write(tmp_path, "entities/SPARQL.md", "x\n")
    write(tmp_path, "notes/sparql.md", "x\n")
    errors = load_vault(tmp_path).errors
    assert len(errors) == 1
    assert "duplicate note name" in errors[0]
    assert "entities/SPARQL.md" in errors[0] and "notes/sparql.md" in errors[0]


def test_excluded_dirs_not_scanned(tmp_path):
    write(tmp_path, "docs/superpowers/a.md", "x\n")
    write(tmp_path, ".obsidian/b.md", "x\n")
    write(tmp_path, "node_modules/c.md", "x\n")
    write(tmp_path, "d.md", "x\n")
    assert [n.path for n in load_vault(tmp_path).notes] == ["d.md"]


def test_dot_dirs_skipped(tmp_path):
    write(tmp_path, ".agents/skills/a/SKILL.md", "x\n")
    write(tmp_path, ".agents/skills/b/SKILL.md", "x\n")
    vault = load_vault(tmp_path)
    assert vault.errors == []
    assert vault.notes == []


def test_git_scope(tmp_path):
    git = ["git", "-C", str(tmp_path)]
    subprocess.run([*git, "init", "-q"], check=True)
    write(tmp_path, ".gitignore", "inbox/*\n")
    write(tmp_path, "inbox/x.md", "---\ntype: [unclosed\n---\n")
    write(tmp_path, "tracked.md", "x\n")
    write(tmp_path, "untracked.md", "x\n")
    subprocess.run([*git, "add", "tracked.md"], check=True)

    default = load_vault(tmp_path)
    assert default.errors == []
    assert sorted(n.path for n in default.notes) == ["tracked.md", "untracked.md"]

    tracked = load_vault(tmp_path, tracked_only=True)
    assert [n.path for n in tracked.notes] == ["tracked.md"]


def test_resolve_wikilink_case_insensitive(tmp_path):
    write(tmp_path, "entities/w3c.md", '---\ntype: "[[Organization]]"\n---\n')
    write(tmp_path, "entities/sparql.md", "x\n")
    vault = load_vault(tmp_path)
    source = note(vault, "entities/sparql.md")
    assert vault.resolve(LinkRef("W3C", False), source).path == "entities/w3c.md"


def test_resolve_markdown_relative(tmp_path):
    write(tmp_path, "ontology/classes/Standard.md", "x\n")
    write(tmp_path, "entities/a.md", "x\n")
    vault = load_vault(tmp_path)
    source = note(vault, "entities/a.md")
    target = vault.resolve(LinkRef("../ontology/classes/Standard.md", True), source)
    assert target.path == "ontology/classes/Standard.md"
    target = vault.resolve(LinkRef("../ONTOLOGY/classes/standard.md", True), source)
    assert target.path == "ontology/classes/Standard.md"


def test_resolve_errors(tmp_path):
    write(tmp_path, "entities/a.md", "x\n")
    write(tmp_path, "templates/class-note.md", "x\n")
    write(tmp_path, "a/sub/x.md", "x\n")
    write(tmp_path, "b/sub/x.md", "x\n")
    vault = load_vault(tmp_path)
    source = note(vault, "entities/a.md")
    assert "dangling" in vault.resolve(LinkRef("missing", False), source)
    assert "dangling" in vault.resolve(LinkRef("missing.md", True), source)
    assert "templates" in vault.resolve(LinkRef("class-note", False), source)
    assert "not a Markdown note" in vault.resolve(LinkRef("x.pdf", True), source)
    assert "ambiguous" in vault.resolve(LinkRef("sub/x", False), source)


def test_unreadable_note_is_named_error(tmp_path):
    write(tmp_path, "notes/bad-date.md", "---\nchecked: 2026-11-31\n---\n")
    (tmp_path / "notes/cp949.md").write_bytes("---\ntitle: 한글\n---\n".encode("cp949"))
    errors = load_vault(tmp_path).errors
    assert len(errors) == 2
    assert errors[0].startswith("notes/bad-date.md: ")
    assert errors[1].startswith("notes/cp949.md: ")


def test_type_key_case_ignored(tmp_path):
    write(tmp_path, "entities/a.md", '---\nType: "[[Standard]]"\n---\n')
    write(tmp_path, "ontology/classes/B.md", "---\nTYPE: class\n---\n")
    kinds = {n.path: n.kind for n in load_vault(tmp_path).notes}
    assert kinds == {"entities/a.md": "entity", "ontology/classes/B.md": "class"}


def test_overlay_adds_and_replaces_notes(make_vault):
    root = make_vault()
    vault = load_vault(root, overlay={
        "entities/new.md": '---\ntype: "[[Standard]]"\nid: new\n---\n',
        "entities/개념.md": '---\ntype: "[[Standard]]"\nid: 개념\nlabel: 바뀜\n---\n',
    })
    by_path = {n.path: n for n in vault.notes}
    assert by_path["entities/new.md"].kind == "entity"
    assert by_path["entities/개념.md"].front["label"] == "바뀜"
    assert not (root / "entities/new.md").exists()


FRONT = 'type: "[[Standard]]"\nid: x\naliases:\n  - "A"\nsources: ["[[src]]"]\nyear: 2017\n'


def test_patch_replaces_only_touched_block():
    out = patch_front_matter(FRONT, {"sources": ["[[src]]", "[[other]]"]})
    assert out == 'type: "[[Standard]]"\nid: x\naliases:\n  - "A"\nsources:\n  - "[[src]]"\n  - "[[other]]"\nyear: 2017\n'


def test_patch_appends_new_key_and_deletes():
    out = patch_front_matter(FRONT, {"publishedBy": "[[w3c]]", "ALIASES": DELETE})
    assert out == 'type: "[[Standard]]"\nid: x\nsources: ["[[src]]"]\nyear: 2017\npublishedBy: "[[w3c]]"\n'


def test_patch_into_empty_front_matter():
    out = patch_front_matter("", {"type": "[[Standard]]", "id": "x", "year": 2017, "verified": True, "tags": []})
    assert out == 'type: "[[Standard]]"\nid: "x"\nyear: 2017\nverified: true\ntags: []\n'


@pytest.mark.parametrize("text", ["1.1", "2026-12-03", "yes", "null", 'say "hi"', "a: b", "#tag", "한글", ""])
def test_strings_round_trip(text):
    out = patch_front_matter("id: x\n", {"v": text, "vs": [text]})
    assert yaml.safe_load(out) == {"id": "x", "v": text, "vs": [text]}


def test_split_and_join_keep_bom_and_body():
    text = "﻿---\nid: x\n---\n\n본문\n"
    assert split_note(text) == ("﻿", "id: x\n", "\n본문\n")
    assert join_note(*split_note(text)) == text


def test_split_needs_closed_front_matter():
    with pytest.raises(ValueError):
        split_note("---\nid: x\n")


def test_patch_quoted_key_replaced_in_place():
    assert patch_front_matter('"version": "1.0"\nid: x\n', {"version": "1.1"}) == 'version: "1.1"\nid: x\n'


def test_patch_refuses_key_forms_it_cannot_place():
    with pytest.raises(ValueError):
        patch_front_matter("{a: 1, b: 2}\n", {"a": 3})

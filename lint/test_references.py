from pathlib import Path

from lint.references import check_note, check_props, main

VALID = """---
type: "[[Reference]]"
title: OWL 2 Primer
url: https://www.w3.org/TR/owl2-primer/
tier: primary
verified: true
checked: 2026-12-02
---
Body.
"""


def write(tmp_path: Path, text: str, name: str = "note.md") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_valid_note_passes(tmp_path):
    assert check_note(write(tmp_path, VALID)) == []


def test_missing_required_property(tmp_path):
    errors = check_note(write(tmp_path, VALID.replace("tier: primary\n", "")))
    assert len(errors) == 1
    assert "tier" in errors[0]


def test_unknown_tier(tmp_path):
    errors = check_note(write(tmp_path, VALID.replace("tier: primary", "tier: blog")))
    assert len(errors) == 1
    assert "tier" in errors[0]


def test_url_must_be_http(tmp_path):
    errors = check_note(write(tmp_path, VALID.replace("https://www.w3.org/TR/owl2-primer/", "ftp://x")))
    assert len(errors) == 1
    assert "url" in errors[0]


def test_type_must_be_reference(tmp_path):
    errors = check_note(write(tmp_path, VALID.replace('type: "[[Reference]]"', "type: reference")))
    assert len(errors) == 1
    assert "type" in errors[0]


def test_type_list_with_reference_passes(tmp_path):
    paper = VALID.replace('type: "[[Reference]]"', 'type:\n  - "[[Reference]]"\n  - "[[Paper]]"')
    assert check_note(write(tmp_path, paper)) == []


def test_type_list_without_reference_fails(tmp_path):
    errors = check_note(write(tmp_path, VALID.replace('type: "[[Reference]]"', 'type:\n  - "[[Paper]]"')))
    assert len(errors) == 1
    assert "type" in errors[0]


def test_verified_must_be_bool(tmp_path):
    errors = check_note(write(tmp_path, VALID.replace("verified: true", "verified: yes please")))
    assert len(errors) == 1
    assert "verified" in errors[0]


def test_checked_accepts_date_and_string(tmp_path):
    assert check_note(write(tmp_path, VALID, "a.md")) == []
    quoted = VALID.replace("checked: 2026-12-02", 'checked: "2026-12-02"')
    assert check_note(write(tmp_path, quoted, "b.md")) == []
    bad = VALID.replace("checked: 2026-12-02", "checked: yesterday")
    errors = check_note(write(tmp_path, bad, "c.md"))
    assert len(errors) == 1
    assert "checked" in errors[0]


def test_malformed_yaml_reports_error(tmp_path):
    path = write(tmp_path, VALID.replace("title: OWL 2 Primer", "title: [unclosed"))
    errors = check_note(path)
    assert len(errors) == 1
    assert str(path) in errors[0]


def test_no_front_matter(tmp_path):
    path = write(tmp_path, "# Just a heading\n")
    errors = check_note(path)
    assert len(errors) == 1
    assert str(path) in errors[0]


def test_main_exit_codes(tmp_path):
    good = write(tmp_path, VALID, "good.md")
    bad = write(tmp_path, "no front matter\n", "bad.md")
    assert main([str(good)]) == 0
    assert main([str(good), str(bad)]) == 1


def test_check_props_without_file():
    errors = check_props({"type": "[[Reference]]", "title": "T", "url": "ftp://x", "tier": "primary",
                          "verified": True, "checked": "2026-12-03"}, "proposed.md")
    assert errors == ["proposed.md: url must start with http:// or https://"]

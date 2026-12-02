from pathlib import Path

from lint.ontology import check_vault, main

REAL_SHAPE = (Path(__file__).resolve().parent.parent / "ontology/shapes/schema.ttl").read_text(encoding="utf-8")
STANDARD = "---\ntype: class\nid: Standard\ncomment: 표준 문서\n---\n"


def write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_empty_vault_passes(tmp_path):
    assert check_vault(tmp_path) == []


def test_kg_error_fails(tmp_path):
    write(tmp_path, "entities/a.md", '---\ntype: "[[Missing]]"\nid: a\n---\n')
    errors = check_vault(tmp_path)
    assert errors and "dangling" in errors[0]


def test_shape_violation_fails(tmp_path):
    write(tmp_path, "ontology/shapes/schema.ttl", REAL_SHAPE)
    write(tmp_path, "ontology/classes/Standard.md", "---\ntype: class\nid: Standard\n---\n")
    errors = check_vault(tmp_path)
    assert len(errors) == 1
    assert "SHACL" in errors[0]


def test_undeclared_keys_pass_real_shape(tmp_path):
    write(tmp_path, "ontology/shapes/schema.ttl", REAL_SHAPE)
    write(tmp_path, "ontology/classes/Standard.md", STANDARD)
    write(tmp_path, "entities/a.md", '---\ntype: "[[Standard]]"\nid: a\nbuildsOn: "[[a]]"\nnote: x\n---\n')
    assert check_vault(tmp_path) == []


def test_shape_parse_error_names_file(tmp_path):
    write(tmp_path, "ontology/shapes/bad.ttl", "kb:x kb:y kb:z .\n")
    errors = check_vault(tmp_path)
    assert len(errors) == 1
    assert "bad.ttl" in errors[0]


def test_main_exit_codes(tmp_path):
    write(tmp_path, "ontology/classes/Standard.md", STANDARD)
    assert main([str(tmp_path)]) == 0
    write(tmp_path, "entities/a.md", '---\ntype: "[[Missing]]"\nid: a\n---\n')
    assert main([str(tmp_path)]) == 1


def test_untracked_turtle_ignored_by_commit_check(tmp_path):
    import subprocess
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True)
    write(tmp_path, "ontology/scratch.ttl", "not turtle\n")
    write(tmp_path, "ontology/shapes/draft.ttl", "not turtle\n")
    assert check_vault(tmp_path) == []


def test_broken_example_fails_check_vault(tmp_path):
    write(tmp_path, "ontology/classes/Standard.md", STANDARD)
    write(tmp_path, "ontology/queries/bad.rq", "# question: x\nSELECT ?s WHERE { ?s a kb:Nothing }\n")
    assert check_vault(tmp_path) == ["ontology/queries/bad.rq: returns no rows"]

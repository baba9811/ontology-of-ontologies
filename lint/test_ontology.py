from pathlib import Path

from lint.ontology import check_dir, main

PREFIXES = """@prefix ex: <https://example.org/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
"""

DATA_LABELED = PREFIXES + 'ex:a a ex:Thing ; rdfs:label "A" .\n'
DATA_UNLABELED = PREFIXES + "ex:a a ex:Thing .\n"
SHAPE = PREFIXES + """ex:ThingShape a sh:NodeShape ;
    sh:targetClass ex:Thing ;
    sh:property [ sh:path rdfs:label ; sh:minCount 1 ] .
"""


def write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_missing_dir_passes(tmp_path):
    assert check_dir(tmp_path / "ontology") == []


def test_valid_turtle_passes(tmp_path):
    write(tmp_path, "core.ttl", DATA_UNLABELED)
    assert check_dir(tmp_path) == []


def test_syntax_error_names_file(tmp_path):
    write(tmp_path, "broken.ttl", "ex:a ex:b ex:c .\n")
    errors = check_dir(tmp_path)
    assert len(errors) == 1
    assert "broken.ttl" in errors[0]


def test_shacl_violation_reported(tmp_path):
    write(tmp_path, "core.ttl", DATA_UNLABELED)
    write(tmp_path, "shapes/thing.ttl", SHAPE)
    errors = check_dir(tmp_path)
    assert len(errors) == 1
    assert "SHACL" in errors[0]


def test_shacl_conforming_passes(tmp_path):
    write(tmp_path, "core.ttl", DATA_LABELED)
    write(tmp_path, "shapes/thing.ttl", SHAPE)
    assert check_dir(tmp_path) == []


def test_main_exit_codes(tmp_path):
    write(tmp_path, "core.ttl", DATA_LABELED)
    assert main([str(tmp_path)]) == 0
    write(tmp_path, "broken.ttl", "ex:a ex:b ex:c .\n")
    assert main([str(tmp_path)]) == 1

from pathlib import Path

import pytest

BASE_FILES = {
    "ontology/classes/Standard.md": "---\ntype: class\nid: Standard\ncomment: 표준 문서\n---\n",
    "ontology/classes/Reference.md": "---\ntype: class\nid: Reference\ncomment: 출처\n---\n",
    "references/src.md": '---\ntype: "[[Reference]]"\nid: src\n---\n',
    "entities/개념.md": '---\ntype: "[[Standard]]"\nid: 개념\nsources: ["[[src]]"]\n---\n',
}


def write_files(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def make_vault(tmp_path):
    """Base vault (Standard, Reference, src, 개념) plus the given files."""
    return lambda **files: write_files(tmp_path, {**BASE_FILES, **files})

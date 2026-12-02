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


RICH_FILES = {
    "ontology/classes/Standard.md": "---\ntype: class\nid: Standard\ncomment: 표준 문서\n---\n",
    "ontology/classes/Reference.md": '---\ntype: class\nid: Reference\ncomment: 출처\nsubClassOf: "prov:Entity"\n---\n',
    "ontology/classes/Organization.md": "---\ntype: class\nid: Organization\ncomment: 조직\n---\n",
    "ontology/properties/publishedBy.md": (
        '---\ntype: property\nid: publishedBy\ncomment: 발행 조직\ndomain: "[[Standard]]"\nrange: "[[Organization]]"\n---\n'
    ),
    "ontology/properties/title.md": '---\ntype: property\nid: title\ncomment: 제목\niri: "dcterms:title"\n---\n',
    "references/src.md": (
        '---\ntype: "[[Reference]]"\nid: src\ntitle: "Source Title"\nurl: "https://example.org/src"\n---\n'
    ),
    "entities/w3c.md": '---\ntype: "[[Organization]]"\nid: w3c\nlabel: W3C\nsources: ["[[src]]"]\n---\n',
    "entities/sparql.md": (
        '---\ntype: "[[Standard]]"\nid: sparql\nlabel: SPARQL\naliases: ["SPARQL Query Language"]\n'
        'publishedBy: "[[w3c]]"\nbuildsOn: "[[개념]]"\nsources: ["[[src]]"]\n---\n'
    ),
    "entities/개념.md": '---\ntype: "[[Standard]]"\nid: 개념\nsources: ["[[src]]"]\n---\n',
    "ontology/queries/q.rq": "# question: 표준은?\nSELECT ?s WHERE { ?s a kb:Standard }\n",
}


@pytest.fixture
def rich_vault(tmp_path):
    """Classes, a declared and an outside-IRI property, labels, aliases, an undeclared key, one example."""
    return write_files(tmp_path, RICH_FILES)

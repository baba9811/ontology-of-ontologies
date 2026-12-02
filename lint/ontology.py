"""Build the knowledge graph from the vault and validate it against SHACL shapes. Usage: python -m lint.ontology [ROOT]"""

import sys
from pathlib import Path

from pyshacl import validate
from rdflib import Graph

from kg.rdf import build


def check_vault(root: Path) -> list[str]:
    root = Path(root)
    # 커밋 검사는 추적 파일만 — 커밋에 안 들어갈 새 노트가 커밋을 막지 않게 함
    result = build(root, tracked_only=True)
    errors = list(result.errors)

    shapes = Graph()
    for path in sorted((root / "ontology" / "shapes").glob("*.ttl")):
        try:
            shapes.parse(path, format="turtle")
        except Exception as exc:  # rdflib raises several unrelated parser exception types
            errors.append(f"{path.relative_to(root)}: Turtle parse error: {exc}".replace("\n", " "))

    if errors or len(shapes) == 0:
        return errors
    conforms, _, report = validate(result.graph, shacl_graph=shapes, inference="none")
    return [] if conforms else [f"SHACL validation failed\n{report}"]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    errors = check_vault(Path(args[0] if args else "."))
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

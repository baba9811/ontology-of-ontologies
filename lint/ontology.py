"""Parse every Turtle file and validate modules against SHACL shapes. Usage: python -m lint.ontology [ROOT]"""

import sys
from pathlib import Path

from pyshacl import validate
from rdflib import Graph


def check_dir(root: Path) -> list[str]:
    root = Path(root)
    if not root.is_dir():
        return []

    shapes_dir = root / "shapes"
    data, shapes, errors = Graph(), Graph(), []
    for path in sorted(root.rglob("*.ttl")):
        target = shapes if shapes_dir in path.parents else data
        try:
            target.parse(path, format="turtle")
        except Exception as exc:  # rdflib raises several unrelated parser exception types
            errors.append(f"{path}: Turtle parse error: {exc}".replace("\n", " "))

    if errors or len(shapes) == 0:
        return errors

    conforms, _, report = validate(data, shacl_graph=shapes, inference="none")
    return [] if conforms else [f"{root}: SHACL validation failed\n{report}"]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    errors = check_dir(Path(args[0] if args else "ontology"))
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

"""Validate the built graph against the SHACL shapes in ontology/shapes/."""

from pathlib import Path

from pyshacl import validate as shacl_validate
from rdflib import Graph

from kg.notes import vault_files
from kg.rdf import Build, build


def validate(root: Path, tracked_only: bool = False, overlay: dict[str, str] | None = None) -> Build:
    """Build the graph; shape parse errors and SHACL violations join its errors."""
    root = Path(root)
    result = build(root, tracked_only, overlay)
    shapes = Graph()
    for rel in vault_files(root, ".ttl", tracked_only):
        if not rel.startswith("ontology/shapes/"):
            continue
        try:
            shapes.parse(root / rel, format="turtle")
        except Exception as exc:  # rdflib raises several unrelated parser exception types
            result.errors.append(f"{rel}: Turtle parse error: {exc}".replace("\n", " "))

    if result.errors or len(shapes) == 0:
        return result
    conforms, _, report = shacl_validate(result.graph, shacl_graph=shapes, inference="none")
    if not conforms:
        result.errors.append(f"SHACL validation failed\n{report}")
    return result

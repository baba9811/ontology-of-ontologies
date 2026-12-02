"""Knowledge graph CLI. Usage: python -m kg {check,report,export [FILE],query QUERY_OR_FILE}"""

import argparse
import sys
from pathlib import Path

from rdflib import Graph, Literal, URIRef

from kg.shapes import validate


def _cell(graph: Graph, term) -> str:
    if term is None:
        return ""
    if isinstance(term, URIRef):
        return graph.namespace_manager.normalizeUri(term)
    if isinstance(term, Literal):
        return str(term)
    return term.n3()


def _query(graph: Graph, text: str) -> str:
    result = graph.query(text)
    if result.type == "ASK":
        return "true" if result.askAnswer else "false"
    if result.type == "SELECT":
        names = [str(v) for v in result.vars]
        rows = ["\t".join(_cell(graph, row[name]) for name in names) for row in result]
        return "\n".join(["\t".join(names), *rows])
    return result.serialize(format="turtle").decode("utf-8")


def main(argv: list[str] | None = None, root: Path = Path(".")) -> int:
    parser = argparse.ArgumentParser(prog="python -m kg")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="print errors, SHACL included; exit 1 if any")
    commands.add_parser("report", help="print errors and warnings; always exit 0")
    export = commands.add_parser("export", help="write the graph as Turtle")
    export.add_argument("file", nargs="?")
    query = commands.add_parser("query", help="run SPARQL; known prefixes need no PREFIX line")
    query.add_argument("query", help="query text, or a path ending in .rq")
    args = parser.parse_args(argv)

    result = validate(Path(root))
    if args.command == "check":
        for error in result.errors:
            print(error, file=sys.stderr)
        return 1 if result.errors else 0
    if args.command == "report":
        for error in result.errors:
            print(f"error: {error}")
        for warning in result.warnings:
            print(f"warning: {warning}")
        return 0
    if args.command == "export":
        if result.errors:
            for error in result.errors:
                print(error, file=sys.stderr)
            return 1
        turtle = result.graph.serialize(format="turtle")
        if args.file:
            Path(args.file).write_text(turtle, encoding="utf-8")
        else:
            sys.stdout.write(turtle)
        return 0

    if result.errors:
        print(f"graph has {len(result.errors)} errors — run python -m kg check", file=sys.stderr)
    text = Path(args.query).read_text(encoding="utf-8") if args.query.endswith(".rq") else args.query
    print(_query(result.graph, text))
    return 0


if __name__ == "__main__":
    sys.exit(main())

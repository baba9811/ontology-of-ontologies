"""Knowledge graph CLI. Usage: python -m kg {check,report,export [FILE],query QUERY_OR_FILE}"""

import argparse
import json
import sys
from pathlib import Path

from kg.shapes import validate
from kg.sparql import ReadError, run_query


def _query_text(result: dict) -> str:
    if result["type"] == "ASK":
        return "true" if result["answer"] else "false"
    if result["type"] == "SELECT":
        rows = ["\t".join(row[name] or "" for name in result["vars"]) for row in result["rows"]]
        return "\n".join(["\t".join(result["vars"]), *rows])
    return result["turtle"]


def main(argv: list[str] | None = None, root: Path = Path(".")) -> int:
    parser = argparse.ArgumentParser(prog="python -m kg")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="print errors, SHACL included; exit 1 if any")
    commands.add_parser("report", help="print errors and warnings; always exit 0")
    export = commands.add_parser("export", help="write the graph as Turtle")
    export.add_argument("file", nargs="?")
    query = commands.add_parser("query", help="run read-only SPARQL; known prefixes need no PREFIX line")
    query.add_argument("query", help="query text, or a path ending in .rq")
    query.add_argument("--limit", type=int, default=100, help="maximum rows or triples")
    query.add_argument("--json", action="store_true", help="print the result as JSON")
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
    text = args.query
    try:
        if text.endswith(".rq"):
            if not Path(text).is_file():
                raise ReadError(f"no such query file: {text}")
            text = Path(text).read_text(encoding="utf-8")
        answer = run_query(result.graph, text, args.limit)
    except ReadError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(answer, ensure_ascii=False, indent=2) if args.json else _query_text(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())

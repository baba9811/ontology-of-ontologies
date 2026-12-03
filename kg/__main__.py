"""Knowledge graph CLI. Usage: python -m kg {check,report,export,query,schema,find,describe,graph,examples,write} --help"""

import argparse
import json
import sys
from pathlib import Path

import yaml

from kg.explore import describe, find, graph, schema
from kg.shapes import validate
from kg.sparql import QUERY_SECONDS, ReadError, check_examples, examples, run_query
from kg.write import Change, write


class _Dumper(yaml.SafeDumper):
    pass


# 여러 줄 문자열(SPARQL)은 이스케이프 대신 | 블록으로 — 그대로 읽고 복사 가능
_Dumper.add_representer(
    str,
    lambda dumper, text: dumper.represent_scalar(
        "tag:yaml.org,2002:str", text, style="|" if "\n" in text else None
    ),
)


def _emit(result, as_json: bool) -> None:
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(yaml.dump(result, Dumper=_Dumper, allow_unicode=True, sort_keys=False))


def _query_text(result: dict) -> str:
    if result["type"] == "ASK":
        return "true" if result["answer"] else "false"
    if result["type"] == "SELECT":
        rows = ["\t".join(row[name] or "" for name in result["vars"]) for row in result["rows"]]
        return "\n".join(["\t".join(result["vars"]), *rows])
    return result["turtle"]


def _write(root: Path, args) -> int:
    try:
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError(f"{args.file} must hold a list of changes")
        answer = write(root, [Change.model_validate(item) for item in data], args.dry_run)
    except (OSError, ValueError) as exc:  # WriteError·JSONDecodeError·pydantic ValidationError 모두 ValueError
        print(exc, file=sys.stderr)
        return 1
    _emit(answer, args.json)
    return 0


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
    query.add_argument("--timeout", type=float, default=QUERY_SECONDS, help="seconds of graph lookups before giving up")
    query.add_argument("--json", action="store_true", help="print the result as JSON")
    as_json = argparse.ArgumentParser(add_help=False)
    as_json.add_argument("--json", action="store_true", help="print JSON instead of YAML")
    overview = commands.add_parser("schema", parents=[as_json], help="schema overview, or one class's detail")
    overview.add_argument("class_ref", nargs="?", metavar="CLASS")
    commands.add_parser("examples", parents=[as_json], help="validated example questions and their SPARQL")
    lookup = commands.add_parser("find", parents=[as_json], help="find nodes by label, alias, id or file name")
    lookup.add_argument("text")
    lookup.add_argument("--type", help="only instances of this class or its subclasses")
    lookup.add_argument("--limit", type=int, default=10)
    detail = commands.add_parser("describe", parents=[as_json], help="facts, labels and sources of one node")
    detail.add_argument("ref", help="CURIE, full IRI or exact name")
    detail.add_argument("--limit", type=int, default=50, help="maximum facts per direction")
    drawing = commands.add_parser("graph", parents=[as_json], help="Mermaid diagram of relations, arcs named by key")
    drawing.add_argument("ref", nargs="?", help="draw this node's neighbourhood; omit for every relation")
    drawing.add_argument("--depth", type=int, default=1, help="hops from REF, both directions")
    drawing.add_argument("--limit", type=int, default=60, help="maximum arcs, at most 500")
    changing = commands.add_parser("write", parents=[as_json], help="validate a change set, then write it or nothing")
    changing.add_argument("file", help="JSON file holding a list of changes")
    changing.add_argument("--dry-run", action="store_true", help="validate and show the diff, write nothing")
    args = parser.parse_args(argv)

    if args.command == "write":
        return _write(Path(root), args)
    result = validate(Path(root))
    if args.command == "check":
        if not result.errors:
            result.errors += check_examples(result.graph, Path(root))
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
    reads = {
        "schema": lambda: schema(result, Path(root), args.class_ref),
        "examples": lambda: {"examples": examples(Path(root)), "graph_errors": len(result.errors)},
        "find": lambda: find(result, args.text, args.type, args.limit),
        "describe": lambda: describe(result, args.ref, args.limit),
        "graph": lambda: graph(result, args.ref, args.depth, args.limit),
    }
    if args.command in reads:
        try:
            answer = reads[args.command]()
        except ReadError as exc:
            print(exc, file=sys.stderr)
            return 1
        if args.command == "graph" and not args.json:
            sys.stdout.write(answer["mermaid"])  # 그림은 Mermaid 원문 그대로 — 코드 블록에 바로 붙임
        else:
            _emit(answer, args.json)
        return 0

    if result.errors:
        print(f"graph has {len(result.errors)} errors — run python -m kg check", file=sys.stderr)
    text = args.query
    try:
        if text.endswith(".rq"):
            if not Path(text).is_file():
                raise ReadError(f"no such query file: {text}")
            text = Path(text).read_text(encoding="utf-8")
        answer = run_query(result.graph, text, args.limit, args.timeout)
    except ReadError as exc:
        print(exc, file=sys.stderr)
        return 1
    answer["graph_errors"] = len(result.errors)
    print(json.dumps(answer, ensure_ascii=False, indent=2) if args.json else _query_text(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())

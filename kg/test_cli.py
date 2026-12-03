import json
from pathlib import Path

import yaml
from rdflib import Graph
from rdflib.namespace import RDF

from kg.__main__ import main
from kg.rdf import KB

STANDARD = "---\ntype: class\nid: Standard\ncomment: 표준 문서\n---\n"
CONCEPT = '---\ntype: "[[Standard]]"\nid: 개념\nsources: ["[[src]]"]\n---\n'
REFERENCE = "---\ntype: class\nid: Reference\ncomment: 출처\n---\n"
SRC = '---\ntype: "[[Reference]]"\nid: src\n---\n'
REAL_SHAPE = (Path(__file__).resolve().parent.parent / "ontology/shapes/schema.ttl").read_text(encoding="utf-8")


def vault(root: Path, **files: str) -> Path:
    files = {
        "ontology/classes/Standard.md": STANDARD,
        "ontology/classes/Reference.md": REFERENCE,
        "references/src.md": SRC,
        "entities/개념.md": CONCEPT,
        **files,
    }
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


DANGLING = {"entities/broken.md": '---\ntype: "[[Missing]]"\nid: broken\n---\n'}


def test_check_exit_codes(tmp_path):
    assert main(["check"], root=vault(tmp_path)) == 0
    assert main(["check"], root=vault(tmp_path, **DANGLING)) == 1


def test_report_returns_zero_with_warnings(tmp_path, capsys):
    root = vault(tmp_path, **{"entities/a.md": '---\ntype: "[[Standard]]"\nid: a\nbuildsOn: "[[개념]]"\n---\n'})
    assert main(["report"], root=root) == 0
    assert "undeclared key 'buildsOn'" in capsys.readouterr().out


def test_export_reparses_with_korean_id(tmp_path):
    out = tmp_path / "out.ttl"
    assert main(["export", str(out)], root=vault(tmp_path)) == 0
    assert (KB["개념"], RDF.type, KB.Standard) in Graph().parse(out, format="turtle")


def test_export_refuses_on_errors(tmp_path, capsys):
    out = tmp_path / "out.ttl"
    assert main(["export", str(out)], root=vault(tmp_path, **DANGLING)) == 1
    assert not out.exists()
    assert "dangling" in capsys.readouterr().err


def test_query_select_prints_header_and_rows(tmp_path, capsys):
    assert main(["query", "SELECT ?s WHERE { ?s a kb:Standard }"], root=vault(tmp_path)) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == ["s", "kb:개념"]


def test_query_from_rq_file(tmp_path, capsys):
    query = tmp_path / "q.rq"
    query.write_text("SELECT ?label WHERE { kb:개념 rdfs:label ?label }\n", encoding="utf-8")
    assert main(["query", str(query)], root=vault(tmp_path)) == 0
    assert capsys.readouterr().out.splitlines() == ["label", "개념"]


def test_query_ask(tmp_path, capsys):
    assert main(["query", "ASK { ?s a kb:Standard }"], root=vault(tmp_path)) == 0
    assert capsys.readouterr().out.strip() == "true"


def test_check_runs_shapes(tmp_path, capsys):
    root = vault(tmp_path, **{
        "ontology/shapes/schema.ttl": REAL_SHAPE,
        "ontology/properties/madeBy.md": "---\ntype: property\nid: madeBy\ncomment: \"\"\nrange: \"[[Standard]]\"\n---\n",
    })
    assert main(["check"], root=root) == 1
    assert "SHACL" in capsys.readouterr().err


def test_query_json(tmp_path, capsys):
    assert main(["query", "--json", "ASK { ?s a kb:Standard }"], root=vault(tmp_path)) == 0
    assert json.loads(capsys.readouterr().out) == {"type": "ASK", "answer": True, "graph_errors": 0}


def test_query_error_exits_1(tmp_path, capsys):
    assert main(["query", "INSERT DATA { kb:a kb:b kb:c }"], root=vault(tmp_path)) == 1
    err = capsys.readouterr().err
    assert "read-only" in err
    assert "Traceback" not in err


def test_query_missing_rq_file(tmp_path, capsys):
    assert main(["query", str(tmp_path / "nope.rq")], root=vault(tmp_path)) == 1
    assert "no such query file" in capsys.readouterr().err


def test_long_inline_query(tmp_path, capsys):
    query = 'SELECT ?s WHERE { ?s a kb:Standard . FILTER(STR(?s) != "' + "x" * 300 + '") }'
    assert main(["query", query], root=vault(tmp_path)) == 0
    assert capsys.readouterr().out.splitlines() == ["s", "kb:개념"]


def test_check_fails_on_broken_example(tmp_path, capsys):
    root = vault(tmp_path, **{"ontology/queries/bad.rq": "# question: x\nSELECT ?s WHERE { ?s a kb:Nothing }\n"})
    assert main(["check"], root=root) == 1
    assert "bad.rq: returns no rows" in capsys.readouterr().err


def test_examples_command_json(tmp_path, capsys):
    root = vault(tmp_path, **{
        "ontology/queries/q.rq": "# question: 표준은?\nASK { ?s a kb:Standard }\n",
        "entities/bad.md": '---\ntype: "[[Nope]]"\nid: bad\n---\n',
    })
    assert main(["examples", "--json"], root=root) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["examples"][0]["question"] == "표준은?"
    assert listing["graph_errors"] == 1


def test_query_json_reports_graph_errors(tmp_path, capsys):
    root = vault(tmp_path, **{"entities/bad.md": '---\ntype: "[[Nope]]"\nid: bad\n---\n'})
    assert main(["query", "--json", "ASK { ?s ?p ?o }"], root=root) == 0
    assert json.loads(capsys.readouterr().out)["graph_errors"] == 1


def test_find_and_describe_cli(tmp_path, capsys):
    root = vault(tmp_path)
    assert main(["find", "개념"], root=root) == 0
    assert yaml.safe_load(capsys.readouterr().out)["matches"][0]["iri"] == "kb:개념"
    assert main(["describe", "--json", "kb:개념"], root=root) == 0
    assert json.loads(capsys.readouterr().out)["iri"] == "kb:개념"
    assert main(["describe", "nope"], root=root) == 1
    assert "no match" in capsys.readouterr().err


def test_schema_cli(tmp_path, capsys):
    root = vault(tmp_path)
    assert main(["schema", "--json"], root=root) == 0
    assert "classes" in json.loads(capsys.readouterr().out)
    assert main(["schema", "Standard"], root=root) == 0
    assert yaml.safe_load(capsys.readouterr().out)["class"]["iri"] == "kb:Standard"


def test_query_evaluation_error_has_no_traceback(tmp_path, capsys):
    assert main(["query", "SELECT (EXISTS { ?s ?p ?o } AS ?e) WHERE { }"], root=vault(tmp_path)) == 1
    err = capsys.readouterr().err
    assert err.startswith("SPARQL evaluation error:")
    assert "Traceback" not in err


def test_graph_cli(tmp_path, capsys):
    root = vault(tmp_path)
    assert main(["graph", "개념"], root=root) == 0
    assert capsys.readouterr().out.startswith("flowchart LR")
    assert main(["graph", "--json"], root=root) == 0
    assert "mermaid" in json.loads(capsys.readouterr().out)


def test_query_timeout_option(tmp_path, capsys):
    cross = "SELECT (COUNT(*) AS ?n) WHERE { ?a ?b ?c . ?d ?e ?f . ?g ?h ?i . ?j ?k ?l . ?m ?n2 ?o }"
    assert main(["query", "--timeout", "0.5", cross], root=vault(tmp_path)) == 1
    assert "timed out after 0.5 s" in capsys.readouterr().err


def test_cli_write(tmp_path, capsys):
    root = vault(tmp_path / "v")
    good = tmp_path / "good.json"
    good.write_text(json.dumps([{"note": "개념", "set": {"label": "새 라벨"}, "source": "[[src]]"}]), encoding="utf-8")
    before = (root / "entities/개념.md").read_text(encoding="utf-8")
    assert main(["write", str(good), "--dry-run", "--json"], root=root) == 0
    assert json.loads(capsys.readouterr().out)["updated"] == ["entities/개념.md"]
    assert (root / "entities/개념.md").read_text(encoding="utf-8") == before
    assert main(["write", str(good)], root=root) == 0
    assert 'label: "새 라벨"' in (root / "entities/개념.md").read_text(encoding="utf-8")

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([{"note": "개념", "set": {"id": "x"}}]), encoding="utf-8")
    assert main(["write", str(bad)], root=root) == 1
    assert "id never changes" in capsys.readouterr().err
    bad.write_text(json.dumps({"note": "개념"}), encoding="utf-8")
    assert main(["write", str(bad)], root=root) == 1
    assert "list" in capsys.readouterr().err

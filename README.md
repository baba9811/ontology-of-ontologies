# ontology-of-ontologies

An Obsidian vault whose knowledge graph describes ontology engineering itself. Its entities are
the W3C standards the graph is built with (RDF, RDF Schema, OWL 2, SKOS, SHACL, SPARQL, PROV-O,
JSON-LD), and its reference notes cover ontology methodology, personal knowledge graphs, LLM
agents and tooling. Notes are written mostly in Korean.

The vault is operated by coding agents. They add sources, maintain the graph and answer
questions from it; Obsidian is only an optional viewer. Every rule they follow is in
[AGENTS.md](AGENTS.md).

## How it works

- Notes are the source of truth. A note whose YAML front matter has a `type` is a class,
  property or entity in the graph; its other keys become relations and attributes.
- `kg/` converts the notes, plus any hand-written Turtle under `ontology/`, to RDF with rdflib
  and validates the result against the SHACL shapes in `ontology/shapes/`.
- Every claim links to a reference note for its source, and every reference note records whether
  its URL was opened and checked.
- A pre-commit hook rejects dangling links, invalid IRIs, SHACL violations, example queries that
  return nothing, and leaked secrets.

## Use

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv run python -m kg schema              # classes, properties and example questions
uv run python -m kg find sparql         # nodes by label, alias, id or file name
uv run python -m kg describe kb:sparql  # one node's facts and sources
uv run python -m kg graph kb:sparql     # Mermaid diagram with relation names on the arcs
uv run python -m kg query 'SELECT ?s ?label WHERE { ?s a kb:Standard ; rdfs:label ?label }'
```

Queries are read-only and local-only. The same reads are an MCP server,
`uv run python -m kg.server`, registered for Claude Code in [.mcp.json](.mcp.json).

## Layout

| Path | Contents |
| --- | --- |
| `notes/` | Study and concept notes |
| `references/` | One note per source, grouped by topic |
| `entities/` | Entity notes, one thing per note |
| `ontology/` | Class and property notes, SHACL shapes, example SPARQL queries |
| `kg/` | Notes → RDF converter, CLI and MCP server |
| `lint/` | Commit-time checks |

## License

[MIT](LICENSE)

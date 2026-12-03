# ontology-of-ontologies

An Obsidian vault whose knowledge graph describes ontology engineering itself: the standards the
graph is built with (RDF, OWL 2, SHACL, SPARQL, …), the tools that support them, the
methodologies that guide the work, and the papers on LLM agents and knowledge graphs — each paper
linked to its research topics and to the standards and tools it uses. Notes are written mostly in
Korean.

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
  return nothing, and leaked secrets. GitHub Actions runs the same checks on every push and pull
  request to `main`, and scans the full git history for secrets.

## Use

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv run python -m kg schema              # classes, properties and example questions
uv run python -m kg find sparql         # nodes by label, alias, id or file name
uv run python -m kg describe kb:sparql  # one node's facts and sources
uv run python -m kg graph kb:sparql     # Mermaid diagram with relation names on the arcs
uv run python -m kg query 'SELECT ?s ?label WHERE { ?s a kb:Standard ; rdfs:label ?label }'
uv run python -m kg write changes.json --dry-run  # validate a change set and show its diff
```

Queries are read-only and local-only. `kg write` adds or changes notes only when the whole vault
then passes `kg check` and the write checks, all files or none; markdownlint, lychee and gitleaks
still run at commit. The same reads and the write are an MCP server,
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

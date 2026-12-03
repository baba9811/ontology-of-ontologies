---
name: query-kg
description: Use when answering any question from the vault's knowledge graph — what is known about a thing, how things relate, which sources back a fact, or whether the graph has an answer at all. Read-only.
---

# Answer a question from the knowledge graph

Read the graph through its six read tools. Never edit notes while answering — and never call
the server's `write` tool here. Writes go through [`ingest-source`](../ingest-source/SKILL.md).

## Tools

Use the `ontology-kg` MCP tools when they are connected. Otherwise run the same reads with
the CLI from the vault root:

| MCP tool | CLI |
| --- | --- |
| `schema` / `schema(class_name)` | `uv run python -m kg schema [CLASS]` |
| `find(text, type)` | `uv run python -m kg find TEXT [--type CLASS]` |
| `describe(ref)` | `uv run python -m kg describe REF` |
| `query(sparql, timeout)` | `uv run python -m kg query 'SPARQL' [--timeout S]` |
| `examples` | `uv run python -m kg examples` |
| `graph(ref, depth)` | `uv run python -m kg graph [REF] [--depth N]` |

Add `--json` to any CLI read for machine-readable output.

## Order

1. `schema` first. Read the classes, the properties and their `reads` line (the direction
   of each relation; `A | B` lists every type seen, most frequent first), and the undeclared
   keys, which are queryable like declared ones. A property with `list` keeps its values in
   note order as an `rdf:Seq`: `?r bibo:authorList/rdf:_1 ?first` is the first author, and
   `?r bibo:authorList ?l . ?l ?m ?a FILTER(REGEX(STR(?m), "#_[1-9][0-9]*$"))` counts every one.
2. `schema CLASS` when the question is about one kind of thing.
3. `find` the things the question names. Take IRIs from its result.
4. `describe` each one. It often answers the question with no SPARQL at all.
5. `query` only for counts, joins or filters across many nodes. Adapt an `examples` query
   when one fits.
6. `graph` when the owner wants to see relations: it returns a Mermaid diagram whose arcs
   carry the note keys. Pass it on inside a ```` ```mermaid ```` block.

## Rules

- Never guess a predicate or an IRI. Use only what `schema`, `find` and `describe` returned.
- In SELECT queries, project an IRI together with its `rdfs:label`.
- On an empty result, go back to `schema`/`find` and fix the query. Never resend the same
  query.
- Stop after three failed queries and report what the graph is missing.
- On a timeout, narrow the query first. Raise `timeout` (default 10 s) only when the
  question really needs a long scan.
- Answer only from tool results, never from model memory. Cite the reference notes that
  `describe` lists under `sources` (their title and url).
- If the graph has no answer, say so plainly.
- If a result reports `graph_errors` above 0, say the graph may be incomplete and run
  `uv run python -m kg check`.

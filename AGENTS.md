# ontology-of-ontologies

Personal Obsidian vault for ontology work. It holds two kinds of material:

- **Notes** — Markdown study and concept notes, in Obsidian's format.
- **A knowledge graph** — class, property and entity notes whose front matter `kg/` converts
  to RDF, plus optional hand-written Turtle. The schema is open: new keys and types may
  appear as material is added, and declaring them is optional.

Agents read, query and maintain everything here. The owner works only through an agent — never
hand the owner a manual check (open Obsidian, look at a graph). Obsidian is an optional viewer.

## Layout

| Path | Contents |
| --- | --- |
| `notes/` | Study and concept notes. Obsidian's default folder for new notes. |
| `references/<group>/` | One note per trusted source. Groups: `standards`, `methodology`, `personal-knowledge-graphs`, `knowledge-graphs`, `llm-agents`, `tooling`. |
| `references/references.base` | Obsidian Bases table over every reference note. |
| `entities/` | Entity notes, one thing per note, and `entities.base`. |
| `ontology/` | Schema notes in `classes/` and `properties/`, SPARQL examples in `queries/`, SHACL shapes in `shapes/`, hand-written Turtle modules, `schema.base`. |
| `templates/` | Obsidian templates: `reference-note`, `class-note`, `property-note`, `entity-note`. |
| `kg/` | Notes → RDF converter, its CLI and the MCP server: six reads and one validated write (Python, run with `uv`). |
| `lint/` | Commit-time check code and its tests (Python, run with `uv`). |
| `inbox/` | Raw sources (papers, PDFs) waiting to be ingested. Git-ignored except `.gitkeep`. |
| `.obsidian/` | Shared vault settings. Per-device `workspace*.json` is git-ignored. |

Add a top-level folder only for a new kind of material, never as a bucket (`misc/`, `utils/`).

## Notes

- **Body links are relative Markdown links**, e.g. `[OWL 2 Primer](../references/standards/w3c-owl-2-primer.md)`.
  Never write `[[wikilinks]]` in the body. Obsidian is configured to generate relative Markdown
  links and to update them on rename; a link broken by a move outside Obsidian fails the commit.
- **Property links are quoted wikilinks**, `publishedBy: "[[w3c]]"` — what Obsidian's property
  editor writes. `kg` resolves and checks them; a dangling one fails the commit.
- **Note names are unique across the vault, ignoring case**, because a wikilink resolves by
  name. That is why templates carry a `-note` suffix.
- **File names never contain spaces** — use `-` (a space becomes `%20` in a Markdown link).
  English names are lowercase kebab-case; Korean names are fine.
- Properties are YAML front matter that Obsidian rewrites itself. Do not reflow it by hand.
- Markdown lint is check-only. Fix findings by hand; never add an auto-fixer or formatter.

## References

- One source per note, created from `templates/reference-note.md`, filed under its group.
- Required properties (enforced by `lint/references.py`):

  | Property | Value |
  | --- | --- |
  | `type` | `"[[Reference]]"` (a link to the `Reference` class note); a paper — journal, conference or workshop paper, or preprint — is the list `["[[Reference]]", "[[Paper]]"]` |
  | `title` | Title as the source states it |
  | `url` | `http(s)://` URL of the source — DOI URL for papers, or an author/institutional open copy when the DOI resolver blocks automated access (keep the DOI in `doi`) |
  | `tier` | `primary` · `peer-reviewed` · `authoritative-doc` · `secondary` |
  | `verified` | `true` only if the URL was opened and its title/date match the note |
  | `checked` | Date of that check, `YYYY-MM-DD` |

  Optional: `authors`, `year`, `doi`, `tags`.
- Tiers (pick the first that fits): `primary` = a standard, specification, official
  technical report or thesis; `peer-reviewed` = a paper published in a journal or conference;
  `authoritative-doc` = official documentation of a tool or project; `secondary` = books,
  preprints, blogs, tutorials, workshop pages.
- Never add a reference or a claim from memory. Open the source first. If a page is
  unreachable or bot-blocked, add it with `verified: false` and say why in the body.
- A claim in a note links to the reference note that backs it. Prefer `primary` sources.

## Ontology

Notes are the source of truth; `kg/` turns them into RDF. Base IRI
`https://ontology-of-ontologies.example/` (prefix `kb:`). Known prefixes: rdf, rdfs, owl, xsd, skos,
dcterms, prov, schema, bibo, cito.

- A note is in the graph if and only if its front matter has `type`. Notes under `templates/`,
  `docs/` and `inbox/` never are.

  | Kind | `type` | Folder | File name |
  | --- | --- | --- | --- |
  | Class | `class` | `ontology/classes/` | UpperCamelCase (`Standard`) |
  | Property | `property` | `ontology/properties/` | lowerCamelCase (`publishedBy`) |
  | Entity | `"[[Class]]"` or a list of them | `entities/`, `references/<group>/` | kebab-case or Korean |

- **Reserved keys** (case ignored). Every kind: `type`, `id`, `label`, `comment`, `aliases`
  (`skos:altLabel`); `tags` and `cssclasses` are ignored. Without `label`, `rdfs:label` is the
  note's `title`, else its file name. Classes: `subClassOf`,
  `equivalentClass`, `iri`. Properties: `domain`, `range`, `subPropertyOf`, `inverseOf`,
  `equivalentProperty`, `iri`, `listIri` (the key's values, in note order and with duplicates,
  also form one `rdf:Seq` under that predicate — `authors` → `bibo:authorList`). Entities: `sources`, links to reference notes
  (`prov:wasDerivedFrom`). Schema keys take a link, a CURIE or a full IRI.
- **Any other key** is a relation when its value is a link and a typed literal otherwise. It
  matches the property note whose `id` equals the key; an undeclared key still works.
- **`id` is the IRI** (`kb:` + `id`). Templates set it to the note name; never change it
  afterwards, so a rename keeps the IRI. Class and property notes must have one. No
  whitespace or ``# / ? % < > " { } | \ ^ ` [ ]``; Hangul is fine.
- **`iri` reuses an outside term** (`iri: "dcterms:title"`). The note then emits nothing about
  that term — never redefine outside vocabulary.
- Reuse existing vocabularies (RDFS, OWL, SKOS, DCTERMS, PROV-O, schema.org) before minting
  new terms. Every new class and property note gets a `comment` definition.
- Quote string values YAML would read as numbers or dates (`version: "1.1"`).
- Hand-written `ontology/**/*.ttl` modules are merged into the graph. Shapes never use
  `sh:closed` — it would turn undeclared keys into failures.

**Fails the commit:** unparseable YAML; a property link that is dangling, ambiguous, or points
into `templates/`, `docs/`, `inbox/` or a non-Markdown file; colliding note names; a duplicate
or invalid `id`, or a schema note without one; a reserved key with a wrong value or on the
wrong kind; `sources` linking to a note that is not a `Reference`; a Turtle parse error; a SHACL violation (declared terms need a label and comment).

**Only reported by `kg report`:** undeclared keys, look-alike keys (`author`/`authors`),
mixed relation/attribute keys, `type` links to non-class notes, links to notes without
`type`, entities without `id` or `sources`, `id` differing from the file name, declared
properties typed `rdf:Property`, percent-encoded keys.

## Checks

One-time setup (also needs Node/`npx` on PATH; the first markdownlint run downloads it):

```bash
brew install lychee
uv tool install pre-commit
pre-commit install
```

Optional: Obsidian's CLI, `/Applications/Obsidian.app/Contents/MacOS/obsidian-cli`,
lets agents run `base:query`, `unresolved` and `eval` against the open vault.

| Command | What it does |
| --- | --- |
| `pre-commit run --all-files` | Everything that runs on commit: markdownlint-cli2, lychee offline over every tracked note, reference properties, knowledge graph + SHACL, `lint/` and `kg/` tests. gitleaks runs too but only scans staged changes. |
| `pre-commit run lychee-external --hook-stage manual --all-files` | External link rot. Manual only — publishers answer bots with 403/429, which are accepted. |
| `gitleaks dir .` | Whole-tree secret scan; needs `brew install gitleaks` (the commit hook only sees staged changes). |
| `uv run python -m kg check` | Errors that would fail a commit, SHACL included, over tracked and untracked files; exit 1 if any. |
| `uv run python -m kg report` | Errors and warnings (undeclared keys, missing sources, …). Always exit 0. |
| `uv run python -m kg export [FILE]` | The graph as Turtle; refuses while there are errors. |
| `uv run python -m kg schema [CLASS]` | Schema overview for agents (classes, properties with reading direction, undeclared keys, example questions), or one class's detail. |
| `uv run python -m kg find TEXT` | Nodes by label, alias, id or file name; `--type CLASS` filters. |
| `uv run python -m kg describe REF` | One node's facts in both directions, with labels and its sources. |
| `uv run python -m kg graph [REF]` | Mermaid diagram of relations, arcs named by note key (`publishedBy`, `sources`); `--depth N` around REF, or every relation. |
| `uv run python -m kg query QUERY_OR_FILE` | Read-only, local-only SPARQL (no Update, `SERVICE`, `FROM`, `GRAPH`); known prefixes need no `PREFIX`; graph lookups stop after `--timeout` seconds (default 10). |
| `uv run python -m kg examples` | Example questions in `ontology/queries/`. Each `.rq` starts with `# question:` and must return rows — `kg check` and the commit hook run them. |
| `uv run python -m kg write CHANGES.json` | Creates or updates notes from a JSON list of changes, only if the whole vault then passes `kg check` — all files or none; `--dry-run` shows the diff. See [Writing notes](#writing-notes). |
| `uv run pytest lint kg -q` | Tests for the check, converter, read and write code. |

Read commands print YAML; add `--json` for JSON. The same reads and `write` are an MCP server,
`uv run python -m kg.server` (stdio), registered for Claude Code in `.mcp.json` — Claude Code
asks once to approve it.

## Writing notes

Add and change notes with `write` (MCP) or `kg write` (CLI) rather than by hand. One call takes a
list of changes:

| Field | Meaning |
| --- | --- |
| `note` | A new note's name (it becomes `id` and file name), or an existing note's name |
| `create` | `reference`, `entity`, `class` or `property`; omit to update |
| `group` | Folder under `references/` (reference create only) |
| `set` / `add` / `remove` | Replace keys (`null` deletes), add list values, remove list values |
| `source` | Reference note backing an entity's new facts; added to `sources` |
| `body` | The whole body; omit on update to keep it |

Values are JSON: a `YYYY-MM-DD` string is written as a date (`checked`), and values compare by
type, so `"1.1"` and `1.1` differ.

The tool derives the path from kind and name, rewrites only the touched front-matter keys, and
writes nothing unless the whole vault then passes `kg check`. It also refuses notes outside
`references/<group>/`, `entities/`, `ontology/classes/` and `ontology/properties/`; an `id`
change; entity facts without `source`; a `type` that is empty or not class links; a name,
alias, title, DOI or URL already used by a note of the same kind (other matches come back as
`similar`); `[[wikilinks]]` or broken links in the body; and personal-data or secret patterns.
Duplicates are checked for created notes only, against every note as it will be after the set.
It never deletes, renames, stages or commits: `git add` created notes before committing.
markdownlint, lychee and gitleaks still run only at commit.

## Privacy

Never commit personal data or secrets: names of private individuals, contact details, IDs,
account numbers, API keys, passwords, tokens. Use placeholders (`ex:PersonA`) when modelling
people. Published authors cited in reference notes (`authors`, file names) are fine. gitleaks
only catches key-shaped secrets — names and contacts are the author's responsibility.

## Commits

- Conventional prefix (`feat`, `fix`, `docs`, `chore`) and a 개조체 subject/body: telegraphic,
  noun-ending Korean (`~함`, `~됨`, or a bare noun), no sentence-final `~한다`/`~했다`.
- Describe what changed, never how the change came about (no review rounds, tool or reviewer
  names).
- No AI attribution trailers or footers.

## Agent notes

- `docs/superpowers/` and `.superpowers/` are local working files: git-excluded and hidden in
  Obsidian. Never commit them.
- Agent skills live in `.agents/skills/<name>/SKILL.md`; `.claude/skills -> ../.agents/skills`
  is a symlink for Claude Code.
- To add a source to the knowledge graph, follow
  [`ingest-source`](.agents/skills/ingest-source/SKILL.md).
- To answer a question from the knowledge graph, follow
  [`query-kg`](.agents/skills/query-kg/SKILL.md).

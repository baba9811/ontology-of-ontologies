# kyubum-ontology

Personal Obsidian vault for ontology work. It holds two kinds of material:

- **Notes** — Markdown study and concept notes, written and read in Obsidian.
- **Ontology files** — formal ontologies in Turtle (`.ttl`), edited outside Obsidian
  (VS Code, Protégé) and validated on commit.

The owner writes in Obsidian; agents edit the files directly. Both must follow the rules below.

## Layout

| Path | Contents |
| --- | --- |
| `notes/` | Study and concept notes. Obsidian's default folder for new notes. |
| `references/<group>/` | One note per trusted source. Groups: `standards`, `methodology`, `personal-knowledge-graphs`, `tooling`. |
| `references/references.base` | Obsidian Bases table over every reference note. |
| `ontology/` | Turtle modules. SHACL shapes go in `ontology/shapes/`. |
| `templates/` | Obsidian templates (`reference-note.md`). |
| `lint/` | Commit-time check code and its tests (Python, run with `uv`). |
| `.obsidian/` | Shared vault settings. Per-device `workspace*.json` is git-ignored. |

Add a top-level folder only for a new kind of material, never as a bucket (`misc/`, `utils/`).

## Notes

- **Internal links are relative Markdown links**, e.g. `[OWL 2 Primer](../references/standards/w3c-owl-2-primer.md)`.
  Never write `[[wikilinks]]`. Obsidian is configured to generate relative Markdown links and
  to update them on rename; a link broken by a move outside Obsidian fails the commit.
- **No internal links inside properties.** Obsidian supports only `[[...]]` there, which the
  link checker cannot follow. Put links in the note body.
- **File names never contain spaces** — use `-` (a space becomes `%20` in a Markdown link).
  English names are lowercase kebab-case; Korean names are fine.
- Properties are YAML front matter that Obsidian rewrites itself. Do not reflow it by hand.
- Markdown lint is check-only. Fix findings by hand; never add an auto-fixer or formatter.

## References

- One source per note, created from `templates/reference-note.md`, filed under its group.
- Required properties (enforced by `lint/references.py`):

  | Property | Value |
  | --- | --- |
  | `type` | `"[[Reference]]"` (a link to the `Reference` class note) |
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

- Turtle only, one module per file, shapes in `ontology/shapes/`.
- The base IRI is chosen when the first module is created; record it here when it is.
- Reuse existing vocabularies (RDFS, OWL, SKOS, DCTERMS, PROV-O, schema.org) before minting
  new terms. Every new class and property gets `rdfs:label` and `rdfs:comment`.
- `lint/ontology.py` parses every `.ttl` and, when shapes exist, validates all modules
  against them with pySHACL.

## Checks

One-time setup (also needs Node/`npx` on PATH; the first markdownlint run downloads it):

```bash
brew install lychee
uv tool install pre-commit
pre-commit install
```

| Command | What it does |
| --- | --- |
| `pre-commit run --all-files` | Everything that runs on commit: markdownlint-cli2, lychee offline over every tracked note, reference properties, Turtle + SHACL, `lint/` tests. gitleaks runs too but only scans staged changes. |
| `pre-commit run lychee-external --hook-stage manual --all-files` | External link rot. Manual only — publishers answer bots with 403/429, which are accepted. |
| `gitleaks dir .` | Whole-tree secret scan; needs `brew install gitleaks` (the commit hook only sees staged changes). |
| `uv run pytest lint -q` | Tests for the check code. |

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
- Shared agent skills, if any are added, go in `.agents/skills/<name>/SKILL.md` with a
  `.claude/skills -> ../.agents/skills` symlink for Claude Code.

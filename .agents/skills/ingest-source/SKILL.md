---
name: ingest-source
description: Use when the owner gives a URL, a file, or drops a file in inbox/ and asks to add it to the knowledge graph. Writes the reference note, then the entity, relation and attribute notes it backs, reusing existing notes and properties.
---

# Ingest a source into the knowledge graph

The vault rules in `AGENTS.md` (Notes, References, Ontology) apply throughout. This skill is
the order of work.

## Rules

- Never write a fact from memory. Every entity, relation and attribute comes from the source
  you opened, and the entity note links to that source's reference note in `sources`.
- Write notes through the `write` tool of the `ontology-kg` MCP server, or
  `uv run python -m kg write CHANGES.json` when it is not connected: one change set per source,
  `dry_run` / `--dry-run` first. It writes nothing unless the whole vault then passes
  `kg check`, and lists every problem of the check stage that refused it — fix them and resend
  until it passes. A note appears in at most one change per set: merge all edits to one note. Edit Markdown by hand
  only for what `write` does not do (renaming, deleting), then run `kg check`.
- Before creating any entity, run `find` on its name and aliases. `write` refuses an exact
  same-kind duplicate and lists near matches under `similar`. Merge into a match instead of
  creating a near-duplicate.
- Before creating a key, read the `comment` of every note in `ontology/properties/`. Reuse a
  property whose definition fits, even if its name differs from the source's wording.
- A new property note needs a `comment` that defines it, and a `range` when it is clear.
- `write` sets `id` to the note name (and `type` of class and property notes); by hand, the
  templates `class-note`, `property-note`, `entity-note`, `reference-note` do. Never change `id`.
- Property values link with quoted wikilinks (`"[[w3c]]"`); body text links with relative
  Markdown links.
- Raw files stay in `inbox/` (git-ignored). Never move a raw paper or PDF into a tracked folder.

## Steps

1. **Reference.** Open the source. Create or update its reference note (`create: reference`,
   `group`), with `verified` and `checked` set from what you actually opened.
2. **Candidates.** List the entities, relations and attributes the source states, each with
   the sentence that supports it.
3. **Entities.** Match each candidate against existing notes (name, `aliases`, `id`). Merge
   into a match; otherwise create an entity (`create: entity`) whose `type` links to a class
   note. A new class is a `create: class` change in the same set.
4. **Relations and attributes.** Match each against existing property notes by their
   `comment`. Reuse one if it fits. Otherwise add a `create: property` change with a
   definition — or, for a one-off, write the key undeclared and leave it to the report.
5. **Write.** Put the reference, entities, classes, properties and values from steps 1–4 in one
   change set; every entity change carries `source` (the reference note from step 1), which
   `write` adds to `sources`. Write the body too (`근거:` line with relative links).
6. **Citations.** Facts live on the citing paper's reference note as
   [`cites`](../../../ontology/properties/cites.md), one link per vault reference its reference
   list contains. A reference-list entry identifies a vault reference note when:
   - the DOI or arXiv id is the same;
   - the URL is the same, ignoring scheme, `www.` and a trailing slash; a W3C `w3.org/TR/` URL
     matches by shortname, dated or not, and the version lives in the shortname
     (`rdf11-concepts` is not `rdf12-concepts`), so an undated `TR/<shortname>/` URL matches
     the note with that same URL;
   - or the title is the same, ignoring case and punctuation, and so is the first author's
     surname when both the entry and the note list authors. A note without `authors` matches
     on its full title alone if nothing in the entry contradicts it; a short name (one or two
     words, like a tool's) counts only as the entry's own title, never inside a URL or another
     work's title.

   A different spec version or book edition is a different document; a preprint and its
   published version are the same paper. No link for an entry that fits two notes or none,
   and never from a paper to itself.
   - Outgoing: for a new paper, read its reference list (Crossref `reference` field, else the
     PDF's reference section) and link each entry that identifies a vault reference.
   - Incoming: for a new source with a DOI, query
     `https://api.opencitations.net/index/v2/citations/doi:<doi>` to find candidate citing
     papers. It only knows citations whose reference entries carry identifiers, so a vault
     paper missing from its answer may still cite the source. Add a link only after reading
     the candidate paper's actual reference entry.

   Write each link into the citing note's change as `"add": {"cites": ["[[<cited>]]"]}`: on
   the new paper's own `create` change for outgoing links, and on one update change per
   existing citing paper for incoming links (several links to one paper share its change).
7. **Check and report.** Run:

   ```bash
   uv run python -m kg check
   uv run python -m kg report
   ```

   `check` must exit 0. The commit check reads only tracked files, so stage every new note
   (`git add`) before the owner commits. Then tell the owner, in a short list: what was added, what was merged
   into existing notes, which properties were newly declared, and which keys were left
   undeclared (the `undeclared key` lines in the report) and why, which `cites` links were
   added, and which vault papers had their reference lists read for the new source — every other
   vault paper is unchecked for citing it.

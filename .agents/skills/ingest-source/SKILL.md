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
- Before creating any entity, search existing notes by file name, `aliases` and `id`, ignoring
  case. Merge into a match instead of creating a near-duplicate.
- Before creating a key, read the `comment` of every note in `ontology/properties/`. Reuse a
  property whose definition fits, even if its name differs from the source's wording.
- A new property note needs a `comment` that defines it, and a `range` when it is clear.
- Use the templates: `class-note`, `property-note`, `entity-note`, `reference-note`. They set
  `id` to the note name; never edit `id` afterwards.
- Property values link with quoted wikilinks (`"[[w3c]]"`); body text links with relative
  Markdown links.
- Raw files stay in `inbox/` (git-ignored). Never move a raw paper or PDF into a tracked folder.

## Steps

1. **Reference.** Open the source. Write or update its reference note under
   `references/<group>/` from `templates/reference-note.md`, with `verified` and `checked`
   set from what you actually opened.
2. **Candidates.** List the entities, relations and attributes the source states, each with
   the sentence that supports it.
3. **Entities.** Match each candidate against existing notes (name, `aliases`, `id`). Merge
   into a match; otherwise create a note in `entities/` from `entity-note`, with `type`
   linking to a class note. A new class gets a note in `ontology/classes/` from `class-note`.
4. **Relations and attributes.** Match each against existing property notes by their
   `comment`. Reuse one if it fits. Otherwise create a property note from `property-note`
   with a definition — or, for a one-off, write the key undeclared and leave it to the report.
5. **Write.** Add the values to the entity notes, with `sources` linking to the reference note
   from step 1. Quote strings YAML would read as numbers or dates (`version: "1.1"`).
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

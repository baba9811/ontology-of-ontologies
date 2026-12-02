"""Views of the vault graph for agents: find a node by name, describe it, read the schema."""

import unicodedata
from urllib.parse import unquote

from rdflib import Literal, URIRef
from rdflib.namespace import PROV, RDF, RDFS, SKOS

from kg.rdf import Build, expand
from kg.sparql import ReadError, term

# describe 가 따로 보여주는 술어 — outgoing 에서 제외
SHOWN_APART = {RDF.type, RDFS.label, SKOS.altLabel, RDFS.comment, PROV.wasDerivedFrom}


def _norm(text) -> str:
    return unicodedata.normalize("NFC", str(text)).casefold().strip()


def _check_limit(limit: int) -> None:
    if limit < 1:
        raise ReadError("limit must be at least 1")


def label(kg: Build, node) -> str | None:
    found = kg.graph.value(node, RDFS.label)
    if found is not None:
        return str(found)
    note = kg.notes.get(node)
    return note.name if note else None


def _fields(kg: Build, node: URIRef) -> list[tuple[str, str]]:
    """Names a node can be found by, normalized: labels, aliases, IRI local name, file name."""
    names = [("label", text) for text in kg.graph.objects(node, RDFS.label)]
    names += [("alias", text) for text in kg.graph.objects(node, SKOS.altLabel)]
    names.append(("id", unquote(str(node).rsplit("/", 1)[-1].rsplit("#", 1)[-1])))
    if note := kg.notes.get(node):
        names.append(("file", note.name))
    return [(field, _norm(text)) for field, text in names if _norm(text)]


def _candidates(kg: Build) -> set[URIRef]:
    nodes = set(kg.notes)
    for predicate in (RDF.type, RDFS.label):
        nodes.update(s for s in kg.graph.subjects(predicate, None) if isinstance(s, URIRef))
    return nodes


def _score(fields: list[tuple[str, str]], query: str):
    """Best (rank key, field): 0 equal, 1 prefix, 2 substring, 3 the name inside the query."""
    best = None
    for field, text in fields:
        if text == query:
            key = (0, 0)
        elif text.startswith(query):
            key = (1, 0)
        elif query in text:
            key = (2, 0)
        elif len(text) >= 2 and text in query:
            key = (3, -len(text))  # 질의 안에 든 이름은 긴 것이 더 구체적
        else:
            continue
        if best is None or key < best[0]:
            best = (key, field)
    return best


def resolve(kg: Build, ref: str) -> URIRef:
    """A CURIE, full IRI or exact name (label, alias, id, file name) to the one node it means."""
    iri = expand(ref)
    graph = kg.graph
    if iri is not None and (
        iri in kg.notes or (iri, None, None) in graph or (None, None, iri) in graph or (None, iri, None) in graph
    ):
        return iri
    wanted = _norm(ref)
    hits = sorted(n for n in _candidates(kg) if any(text == wanted for _, text in _fields(kg, n)))
    if len(hits) == 1:
        return hits[0]
    if hits:
        names = ", ".join(f"{term(graph, n)} ({label(kg, n)})" for n in hits)
        raise ReadError(f"ambiguous '{ref}': {names}")
    raise ReadError(f"no match for '{ref}' — call find with part of the name")


def _class_and_subclasses(kg: Build, cls: URIRef) -> set:
    return set(kg.graph.transitive_subjects(RDFS.subClassOf, cls))


def find(kg: Build, text: str, type: str | None = None, limit: int = 10) -> dict:
    _check_limit(limit)
    query = _norm(text)
    if not query:
        raise ReadError("text must not be empty")
    allowed = _class_and_subclasses(kg, resolve(kg, type)) if type else None
    scored = []
    for node in _candidates(kg):
        types = set(kg.graph.objects(node, RDF.type))
        if allowed is not None and not types & allowed:
            continue
        hit = _score(_fields(kg, node), query)
        if hit:
            scored.append((hit[0], _norm(label(kg, node) or ""), str(node), node, hit[1], types))
    scored.sort(key=lambda item: item[:3])
    matches = []
    for *_, node, field, types in scored[:limit]:
        note = kg.notes.get(node)
        matches.append({
            "iri": term(kg.graph, node),
            "label": label(kg, node),
            "types": sorted(term(kg.graph, t) for t in types),
            "note": note.path if note else None,
            "matched": field,
        })
    return {"matches": matches, "graph_errors": len(kg.errors)}


def _fact(kg: Build, predicate, value) -> dict:
    graph = kg.graph
    literal = isinstance(value, Literal)
    return {
        "predicate": term(graph, predicate),
        "predicate_label": label(kg, predicate),
        "value": term(graph, value),
        "value_label": None if literal else label(kg, value),
        "datatype": term(graph, value.datatype) if literal and value.datatype else None,
        "lang": value.language if literal else None,
    }


def describe(kg: Build, ref: str, limit: int = 50) -> dict:
    _check_limit(limit)
    node = resolve(kg, ref)
    graph = kg.graph
    outgoing = sorted(
        ((p, o) for p, o in graph.predicate_objects(node) if p not in SHOWN_APART),
        key=lambda po: (str(po[0]), str(po[1])),
    )
    incoming = sorted(graph.subject_predicates(node), key=lambda sp: (str(sp[1]), str(sp[0])))
    sources = []
    for source in sorted(graph.objects(node, PROV.wasDerivedFrom), key=str):
        facts = {
            term(graph, p): str(o)
            for p, o in sorted(graph.predicate_objects(source), key=lambda po: str(po[0]))
            if isinstance(o, Literal) and p not in SHOWN_APART
        }
        sources.append({"iri": term(graph, source), "label": label(kg, source), "facts": facts})
    note = kg.notes.get(node)
    comment = graph.value(node, RDFS.comment)
    return {
        "iri": term(graph, node),
        "label": label(kg, node),
        "aliases": sorted(str(a) for a in graph.objects(node, SKOS.altLabel)),
        "comment": str(comment) if comment is not None else None,
        "note": note.path if note else None,
        "types": [{"iri": term(graph, t), "label": label(kg, t)} for t in sorted(graph.objects(node, RDF.type), key=str)],
        "outgoing": [_fact(kg, p, o) for p, o in outgoing[:limit]],
        "incoming": [
            {
                "subject": term(graph, s),
                "subject_label": label(kg, s),
                "predicate": term(graph, p),
                "predicate_label": label(kg, p),
            }
            for s, p in incoming[:limit]
        ],
        "sources": sources,
        "truncated": {"outgoing": len(outgoing) > limit, "incoming": len(incoming) > limit},
        "graph_errors": len(kg.errors),
    }

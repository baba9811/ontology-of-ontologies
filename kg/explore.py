"""Views of the vault graph for agents: find a node by name, describe it, read the schema."""

import re
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

from rdflib import BNode, Literal, URIRef
from rdflib.namespace import OWL, PROV, RDF, RDFS, SKOS, XSD

from kg.notes import prop
from kg.rdf import PREFIXES, Build, expand
from kg.sparql import ReadError, examples, term

# describe 가 따로 보여주는 술어 — outgoing 에서 제외
SHOWN_APART = {RDF.type, RDFS.label, SKOS.altLabel, RDFS.comment, PROV.wasDerivedFrom}
RESERVED = {
    "type": RDF.type,
    "label": RDFS.label,
    "aliases": SKOS.altLabel,
    "comment": RDFS.comment,
    "sources": PROV.wasDerivedFrom,
}
# 노트 키가 아닌 술어 — 예약 키와 스키마 키
NOT_KEYS = {
    *RESERVED.values(),
    RDFS.subClassOf,
    OWL.equivalentClass,
    RDFS.domain,
    RDFS.range,
    RDFS.subPropertyOf,
    OWL.inverseOf,
    OWL.equivalentProperty,
}
PROPERTY_KINDS = (OWL.ObjectProperty, OWL.DatatypeProperty, RDF.Property)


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


def _display(kg: Build, node) -> str:
    """Label, else CURIE — outside terms such as owl:Class carry no label."""
    return label(kg, node) or term(kg.graph, node)


def _local(node) -> str:
    return unquote(str(node).rsplit("/", 1)[-1].rsplit("#", 1)[-1])


def _fields(kg: Build, node: URIRef) -> list[tuple[str, str]]:
    """Names a node can be found by, normalized: labels, aliases, IRI local name, file name."""
    names = [("label", text) for text in kg.graph.objects(node, RDFS.label)]
    names += [("alias", text) for text in kg.graph.objects(node, SKOS.altLabel)]
    names.append(("id", _local(node)))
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


def resolve(kg: Build, ref: str, among: set | None = None) -> URIRef:
    """A CURIE, full IRI (bare or in <>) or exact name (label, alias, id, file name) to the one node it means.

    `among` limits name matches to those nodes — a class lookup is not shadowed by a same-named title."""
    # CURIE 로 못 쓰는 IRI 는 결과에 <…> 로 찍힘 — urn: 등 http 밖 IRI 도 그대로 받음
    iri = URIRef(ref[1:-1]) if ref.startswith("<") and ref.endswith(">") else expand(ref)
    graph = kg.graph
    if iri is not None and (
        iri in kg.notes or iri in kg.lists.values() or (iri, None, None) in graph or (None, None, iri) in graph or (None, iri, None) in graph
    ):
        return iri
    wanted = _norm(ref)
    pool = _candidates(kg) if among is None else among
    hits = sorted(n for n in pool if any(text == wanted for _, text in _fields(kg, n)))
    if len(hits) == 1:
        return hits[0]
    if hits:
        # 같은 이름의 문서·도구처럼 라벨이 겹칠 때 타입으로 구별
        names = ", ".join(
            f"{term(graph, n)} ({', '.join([_display(kg, n)] + sorted(_display(kg, t) for t in graph.objects(n, RDF.type)))})"
            for n in hits
        )
        raise ReadError(f"ambiguous '{ref}': {names}")
    raise ReadError(f"no match for '{ref}' — call find with part of the name")


def _resolve_class(kg: Build, ref: str) -> URIRef:
    try:
        cls = resolve(kg, ref, among={c for c in kg.graph.subjects(RDF.type, OWL.Class) if isinstance(c, URIRef)})
    except ReadError:
        cls = resolve(kg, ref)  # 클래스 아닌 이름 — 그 노드로 풀어 아래에서 'not a class' 보고
    if (cls, RDF.type, OWL.Class) not in kg.graph:
        raise ReadError(f"'{ref}' is not a class")
    return cls


def _class_and_subclasses(kg: Build, cls: URIRef) -> set:
    return set(kg.graph.transitive_subjects(RDFS.subClassOf, cls))


def find(kg: Build, text: str, type: str | None = None, limit: int = 10) -> dict:
    _check_limit(limit)
    query = _norm(text)
    if not query:
        raise ReadError("text must not be empty")
    allowed = _class_and_subclasses(kg, _resolve_class(kg, type)) if type else None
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


def _predicate_label(kg: Build, predicate) -> str | None:
    """Label, or the reserved note key (sources, type) for predicates with none."""
    return label(kg, predicate) or KEY_OF_RESERVED.get(predicate)


def _fact(kg: Build, predicate, value) -> dict:
    graph = kg.graph
    literal = isinstance(value, Literal)
    return {
        "predicate": term(graph, predicate),
        "predicate_label": _predicate_label(kg, predicate),
        "value": term(graph, value),
        "value_label": None if literal else label(kg, value),
        "datatype": term(graph, value.datatype) if literal and value.datatype else None,
        "lang": value.language if literal else None,
    }


_MEMBERSHIP = re.compile(re.escape(f"{RDF}_") + r"([1-9][0-9]*)")


def _index(predicate) -> int | None:
    """n of a container membership property rdf:_n (n ≥ 1), else None."""
    match = _MEMBERSHIP.fullmatch(str(predicate))
    return int(match.group(1)) if match else None


def _seq(kg: Build, node) -> list | None:
    """Members of a typed rdf:Seq blank node in rdf:_n order, duplicates kept; None for anything else."""
    if not isinstance(node, BNode) or (node, RDF.type, RDF.Seq) not in kg.graph:
        return None
    numbered = [(_index(p), o) for p, o in kg.graph.predicate_objects(node) if _index(p)]
    return [o for _, o in sorted(numbered, key=lambda no: no[0])]


def _facts(kg: Build, node) -> list[tuple]:
    """(predicate, value) pairs sorted; a listIri Seq shows as its members, never as a blank node.

    With its flat predicate present, the one Seq orders that predicate's values and is not shown
    itself; otherwise its members appear under the list predicate.
    """
    graph = kg.graph
    pairs = sorted(
        ((p, o) for p, o in graph.predicate_objects(node) if p not in SHOWN_APART),
        key=lambda po: (str(po[0]), str(po[1])),
    )
    flat_of = {listed: flat for flat, listed in kg.lists.items()}
    ordering = {}  # flat predicate -> (its Seq node, members)
    for flat, listed in kg.lists.items():
        seqs = [s for s in graph.objects(node, listed) if _seq(kg, s) is not None]
        if len(seqs) == 1 and (node, flat, None) in graph:
            ordering[flat] = (seqs[0], _seq(kg, seqs[0]))
    out, done = [], set()
    for p, o in pairs:
        if p in ordering:
            if p not in done:
                done.add(p)
                members = ordering[p][1]
                # Seq 밖 값(손으로 쓴 Turtle 등)은 Seq 순서 뒤에 붙임
                out += [(p, m) for m in members] + [(q, v) for q, v in pairs if q == p and v not in members]
            continue
        if p in flat_of and ordering.get(flat_of[p], (None,))[0] == o:
            continue
        members = _seq(kg, o) if p in flat_of else None
        out += [(p, o)] if members is None else [(p, m) for m in members]
    return out


def describe(kg: Build, ref: str, limit: int = 50) -> dict:
    _check_limit(limit)
    node = resolve(kg, ref)
    graph = kg.graph
    outgoing = _facts(kg, node)
    # Seq 의 rdf:_n 은 목록 주인 쪽에서 보임 — 빈 노드 주어는 resolve 로 되읽히지 않음
    incoming = sorted(
        ((s, p) for s, p in graph.subject_predicates(node) if not (isinstance(s, BNode) and _index(p))),
        key=lambda sp: (str(sp[1]), str(sp[0])),
    )
    sources = []
    for source in sorted(graph.objects(node, PROV.wasDerivedFrom), key=str):
        values: dict[str, list[str]] = {}
        for p, o in _facts(kg, source):
            if isinstance(o, Literal):
                values.setdefault(term(graph, p), []).append(str(o))
        # 값 하나면 문자열, 여럿이면 목록 — 저자 여럿인 출처에서 값이 사라지지 않게 · 순서는 _facts 그대로
        facts = {p: v[0] if len(v) == 1 else v for p, v in sorted(values.items())}
        sources.append({"iri": term(graph, source), "label": label(kg, source), "facts": facts})
    note = kg.notes.get(node)
    # iri 로 바깥 용어를 재사용한 노트는 그래프에 comment 를 쓰지 않음 — 노트 값으로 보충
    comment = graph.value(node, RDFS.comment)
    if comment is None and note is not None:
        comment = prop(note.front, "comment")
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
                "predicate_label": _predicate_label(kg, p),
            }
            for s, p in incoming[:limit]
        ],
        "sources": sources,
        "truncated": {"outgoing": len(outgoing) > limit, "incoming": len(incoming) > limit},
        "graph_errors": len(kg.errors),
    }


def _values(objects: list) -> str | None:
    kinds = {isinstance(o, Literal) for o in objects}
    if not kinds:
        return None
    return "mixed" if len(kinds) == 2 else ("literal" if True in kinds else "link")


def _common_types(kg: Build, nodes) -> str | None:
    """Each node's most specific types, most frequent first: 'Paper | Methodology'."""
    graph = kg.graph
    counts = Counter()
    for node in set(nodes):
        types = set(graph.objects(node, RDF.type))
        # 하위 클래스와 함께 단언된 상위 클래스는 뺌 — Paper·Reference 이중 타입이 둘로 세지지 않게
        supers = {s for t in types for s in graph.transitive_objects(t, RDFS.subClassOf) if s != t}
        counts.update(types - supers)
    if not counts:
        return None
    return " | ".join(_display(kg, t) for t, _ in sorted(counts.items(), key=lambda tc: (-tc[1], str(tc[0]))))


def _reads(kg: Build, predicate: URIRef, name: str) -> str:
    """Reading direction, e.g. 'Standard —publishedBy→ Organization'."""
    graph = kg.graph
    pairs = list(graph.subject_objects(predicate))
    domain = graph.value(predicate, RDFS.domain)
    subject = label(kg, domain) if domain is not None else _common_types(kg, [s for s, _ in pairs])
    range_ = graph.value(predicate, RDFS.range)
    if range_ is not None:
        obj = term(graph, range_) if str(range_).startswith(str(XSD)) else label(kg, range_)
    elif pairs and all(isinstance(o, Literal) for _, o in pairs):
        obj = "literal"
    else:
        obj = _common_types(kg, [o for _, o in pairs if isinstance(o, URIRef)])
    return f"{subject or '?'} —{name}→ {obj or '?'}"


def _classes(kg: Build) -> list[URIRef]:
    return sorted((c for c in kg.graph.subjects(RDF.type, OWL.Class) if isinstance(c, URIRef)), key=str)


def _instances(kg: Build, cls: URIRef) -> set:
    return {s for c in _class_and_subclasses(kg, cls) for s in kg.graph.subjects(RDF.type, c)}


def _text(value) -> str | None:
    return str(value) if value not in (None, "") else None


def _class_info(kg: Build, cls: URIRef) -> dict:
    graph = kg.graph
    return {
        "iri": term(graph, cls),
        "label": label(kg, cls),
        "comment": _text(graph.value(cls, RDFS.comment)),
        "superclasses": sorted(term(graph, o) for o in graph.objects(cls, RDFS.subClassOf)),
        "instances": len(_instances(kg, cls)),
    }


def _value_types(kg: Build, value) -> set[str]:
    if isinstance(value, Literal):
        if value.language:
            return {"rdf:langString"}
        return {term(kg.graph, value.datatype or XSD.string)}
    return {term(kg.graph, t) for t in kg.graph.objects(value, RDF.type)}


def _class_detail(kg: Build, ref: str) -> dict:
    graph = kg.graph
    cls = _resolve_class(kg, ref)
    members = _instances(kg, cls)
    out_uses, out_values, in_uses, in_from = Counter(), {}, Counter(), {}
    for node in members:
        for p, o in graph.predicate_objects(node):
            if p not in NOT_KEYS:
                out_uses[p] += 1
                out_values.setdefault(p, set()).update(_value_types(kg, o))
        for s, p in graph.subject_predicates(node):
            if p not in NOT_KEYS:
                in_uses[p] += 1
                in_from.setdefault(p, set()).update(term(graph, t) for t in graph.objects(s, RDF.type))
    info = _class_info(kg, cls)
    info["subclasses"] = sorted(term(graph, s) for s in graph.subjects(RDFS.subClassOf, cls))
    return {
        "class": info,
        "outgoing": [
            {"predicate": term(graph, p), "label": label(kg, p) or _local(p), "uses": n, "values": sorted(out_values[p])}
            for p, n in sorted(out_uses.items(), key=lambda item: str(item[0]))
        ],
        "incoming": [
            {"predicate": term(graph, p), "label": label(kg, p) or _local(p), "uses": n, "from": sorted(in_from[p])}
            for p, n in sorted(in_uses.items(), key=lambda item: str(item[0]))
        ],
        "graph_errors": len(kg.errors),
    }


def schema(kg: Build, root: Path, class_ref: str | None = None) -> dict:
    """The overview agents load before querying, or one class's detail."""
    if class_ref:
        return _class_detail(kg, class_ref)
    graph = kg.graph
    declared = {iri: note for iri, note in kg.notes.items() if note.kind == "property"}
    properties = []
    for iri, note in declared.items():
        key = str(prop(note.front, "id") or note.name)
        objects = list(graph.objects(None, iri))
        properties.append({
            "key": key,
            "iri": term(graph, iri),
            "label": _text(prop(note.front, "label")) or note.name,
            "comment": _text(prop(note.front, "comment")),
            "kind": next((term(graph, k) for k in PROPERTY_KINDS if (iri, RDF.type, k) in graph), None),
            "domain": sorted(term(graph, d) for d in graph.objects(iri, RDFS.domain)),
            "range": sorted(term(graph, r) for r in graph.objects(iri, RDFS.range)),
            "uses": len(objects),
            "values": _values(objects),
            "reads": _reads(kg, iri, key),
        })
        if iri in kg.lists:
            properties[-1]["list"] = term(graph, kg.lists[iri])
    undeclared = []
    # listIri 와 rdf:_n 은 속성의 list 로만 보임 — 키처럼 세면 rdf:_1…rdf:_53 이 목록을 덮음
    hidden = set(kg.lists.values()) | {p for p in graph.predicates() if _index(p)}
    for predicate in sorted(set(graph.predicates()) - NOT_KEYS - set(declared) - hidden, key=str):
        pairs = sorted(graph.subject_objects(predicate), key=lambda so: (str(so[0]), str(so[1])))
        undeclared.append({
            "iri": term(graph, predicate),
            "uses": len(pairs),
            "values": _values([o for _, o in pairs]),
            "example": term(graph, pairs[0][0]),
            "reads": _reads(kg, predicate, _local(predicate)),
        })
    return {
        "prefixes": dict(PREFIXES),
        "classes": [_class_info(kg, c) for c in _classes(kg)],
        "properties": sorted(properties, key=lambda item: item["key"].casefold()),
        "undeclared": undeclared,
        "reserved": {key: term(graph, iri) for key, iri in RESERVED.items()},
        "examples": [{"file": e["file"], "question": e["question"]} for e in examples(root)],
        "graph_errors": len(kg.errors),
    }


# 그림에 그리는 관계 — 예약·스키마 술어는 빼고 sources(prov:wasDerivedFrom)만 남김
# 손으로 쓴 Turtle 의 클래스·속성 공리(IRI 양끝)도 제외 · owl:sameAs 같은 인스턴스 관계는 그림
NOT_DRAWN = (NOT_KEYS - {PROV.wasDerivedFrom}) | {OWL.disjointWith, OWL.complementOf, OWL.propertyDisjointWith}
KEY_OF_RESERVED = {iri: key for key, iri in RESERVED.items()}
MERMAID_MAX_EDGES = 500  # Mermaid 기본 maxEdges — 초과 시 렌더 실패


def _name(node: URIRef) -> str:
    return _local(node) or str(node)  # `/`·`#` 로 끝나는 IRI 는 로컬 이름이 빔


def _arc_key(kg: Build, predicate: URIRef) -> str:
    """The key a note writes for this predicate: reserved key, property note id, or local name."""
    if predicate in KEY_OF_RESERVED:
        return KEY_OF_RESERVED[predicate]
    note = kg.notes.get(predicate)
    if note is not None and note.kind == "property":
        return str(prop(note.front, "id") or note.name)
    return _name(predicate)


def _arcs(kg: Build) -> set:
    return {
        (s, p, o)
        for s, p, o in kg.graph
        if isinstance(s, URIRef) and isinstance(o, URIRef) and p not in NOT_DRAWN
    }


# 따옴표 라벨 안에서도 Mermaid 가 해석하는 문자 — 엔티티 코드로 치환 (`%%` 주석·HTML 태그·`#…;` 엔티티·화살표 라벨 구분자)
MERMAID_CODES = str.maketrans(
    {c: f"#{ord(c)};" for c in '#"<>&|[]{}%`'} | {"\n": " ", "\r": " "}
)


def _mermaid(text: str) -> str:
    return text.translate(MERMAID_CODES)


def _node_text(kg: Build, node: URIRef) -> str:
    types = sorted(label(kg, t) or _name(t) for t in kg.graph.objects(node, RDF.type) if isinstance(t, URIRef))
    name = label(kg, node) or _name(node)
    return _mermaid(f"{name} ({', '.join(types)})" if types else name)


def _by_iri(arcs) -> list:
    return sorted(arcs, key=lambda a: (str(a[0]), str(a[1]), str(a[2])))


def graph(kg: Build, ref: str | None = None, depth: int = 1, limit: int = 60) -> dict:
    """Mermaid flowchart of relation arcs, labelled with the key a note writes (RDF 1.1 Concepts §1.1)."""
    _check_limit(limit)
    limit = min(limit, MERMAID_MAX_EDGES)
    if depth < 1:
        raise ReadError("depth must be at least 1")
    arcs = _arcs(kg)
    start = resolve(kg, ref) if ref is not None else None
    if start is None:
        ordered = _by_iri(arcs)
    else:
        # 홉 순서로 나열 — limit 으로 잘려도 REF 에 닿는 arc 가 먼저 남음
        seen, frontier, ordered = {start}, {start}, []
        for _ in range(depth):
            touching = {a for a in arcs if a[0] in frontier or a[2] in frontier} - set(ordered)
            ordered += _by_iri(touching)
            frontier = {n for s, _, o in touching for n in (s, o)} - seen
            if not frontier:
                break
            seen |= frontier
    shown = ordered[:limit]
    ids: dict[URIRef, str] = {}
    for node in ([start] if start is not None else []) + [n for s, _, o in shown for n in (s, o)]:
        ids.setdefault(node, f"n{len(ids)}")
    lines = ["flowchart LR"]
    lines += [f'    {ids[node]}["{_node_text(kg, node)}"]' for node in ids]
    lines += [f'    {ids[s]} -->|"{_mermaid(_arc_key(kg, p))}"| {ids[o]}' for s, p, o in shown]
    if len(ordered) > limit:
        lines.append(f"    %% truncated: shown {limit} of {len(ordered)} arcs")
    return {
        "mermaid": "\n".join(lines) + "\n",
        "nodes": len(ids),
        "edges": len(shown),
        "truncated": len(ordered) > limit,
        "graph_errors": len(kg.errors),
    }

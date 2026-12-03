"""Build an RDF graph from vault notes plus hand-written Turtle modules."""

import datetime
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, PROV, RDF, RDFS, SKOS, XSD

from kg.notes import Note, Vault, load_vault, parse_link, prop, vault_files

BASE = "https://ontology-of-ontologies.example/"
KB = Namespace(BASE)
PREFIXES: dict[str, str] = {
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "owl": "http://www.w3.org/2002/07/owl#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "dcterms": "http://purl.org/dc/terms/",
    "prov": "http://www.w3.org/ns/prov#",
    "schema": "https://schema.org/",
    "bibo": "http://purl.org/ontology/bibo/",
    "cito": "http://purl.org/spar/cito/",
    "kb": BASE,
}
ID_PATTERN = re.compile(r'[^\s#/?%<>"{}|\\^`\[\]]+')
_FORBIDDEN = re.compile(r'[\s#/?%<>"{}|\\^`\[\]]')
_HTTP_IRI = re.compile(r'https?://[^\s<>"{}|\\^`]+')
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

IGNORED_KEYS = {"tags", "cssclasses"}
SCHEMA_KEYS = {
    "class": {"subclassof": RDFS.subClassOf, "equivalentclass": OWL.equivalentClass},
    "property": {
        "domain": RDFS.domain,
        "range": RDFS.range,
        "subpropertyof": RDFS.subPropertyOf,
        "inverseof": OWL.inverseOf,
        "equivalentproperty": OWL.equivalentProperty,
    },
    "entity": {},
}
KIND_KEYS = {
    "class": {*SCHEMA_KEYS["class"], "iri"},
    "property": {*SCHEMA_KEYS["property"], "iri", "listiri"},
    "entity": {"sources"},
}
KIND_ONLY_KEYS = set().union(*KIND_KEYS.values())

_NOT_LINK = object()
_BROKEN = object()


def expand(value: str) -> URIRef | None:
    """Expand a known-prefix CURIE or accept a full http(s) IRI."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if _HTTP_IRI.fullmatch(value):
        return URIRef(value)
    prefix, sep, local = value.partition(":")
    if sep and prefix in PREFIXES and local and ID_PATTERN.fullmatch(local):
        return URIRef(PREFIXES[prefix] + local)
    return None


def iri_segment(text: str) -> str:
    """Percent-encode only IRI-unsafe characters; Hangul and other Unicode stay as is."""
    return _FORBIDDEN.sub(lambda m: "".join(f"%{b:02X}" for b in m.group().encode("utf-8")), text)


def _lang(text: str) -> str:
    return "ko" if any("가" <= ch <= "힣" for ch in text) else "en"


def _items(value) -> list:
    return value if isinstance(value, list) else [value]


def _literal(value) -> Literal:
    if isinstance(value, (bool, int, datetime.date)):
        return Literal(value)
    if isinstance(value, float):
        return Literal(format(Decimal(str(value)), "f"), datatype=XSD.decimal)
    text = str(value)
    if _ISO_DATE.fullmatch(text):
        try:
            datetime.date.fromisoformat(text)
            return Literal(text, datatype=XSD.date)
        except ValueError:
            pass
    if text.startswith(("http://", "https://")):
        return Literal(text, datatype=XSD.anyURI)
    return Literal(text)


def _normalized(key: str) -> str:
    """Spelling used to spot near-duplicate keys: case, -/_ and one plural s ignored."""
    flat = key.casefold().replace("-", "").replace("_", "")
    return flat[:-1] if flat.endswith("s") else flat


@dataclass
class Build:
    graph: Graph
    errors: list[str]
    warnings: list[str]
    notes: dict[URIRef, Note] = field(default_factory=dict)  # IRI -> its note; outside IRIs too
    lists: dict[URIRef, URIRef] = field(default_factory=dict)  # property IRI -> listIri (rdf:Seq in note order)


class _Converter:
    def __init__(self, vault: Vault):
        self.vault = vault
        # 알려진 prefix 만 — rdflib 기본 바인딩(foaf 등)은 출력 CURIE 를 질의·resolve 가 못 읽게 함
        self.graph = Graph(bind_namespaces="none")
        for prefix, namespace in PREFIXES.items():
            self.graph.namespace_manager.bind(prefix, namespace, override=True)
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.iris: dict[str, URIRef] = {}
        self.external: set[str] = set()
        self.declared: dict[str, tuple[Note, str]] = {}  # casefold id -> (property note, id)
        self.usage: dict[str, dict] = {}  # canonical key -> notes, link/literal flags, declared note
        self.encoded: set[str] = set()
        self.untyped: set[str] = set()
        self.idents: dict[str, str] = {}
        self.with_sources: set[str] = set()
        self.lists: dict[str, URIRef] = {}  # property note path -> listIri

    def iri_of(self, note: Note) -> URIRef:
        return self.iris.get(note.path) or KB[iri_segment(note.name)]

    def target(self, note: Note, key: str, value):
        """Resolve a link value: the target note, _NOT_LINK, or _BROKEN after logging."""
        ref = parse_link(value)
        if ref is None:
            return _NOT_LINK
        found = self.vault.resolve(ref, note)
        if isinstance(found, str):
            self.errors.append(f"{note.path}: {key}: {found}")
            return _BROKEN
        return found

    def assign_iris(self) -> None:
        seen: dict[str, list[str]] = {}
        for note in self.vault.graph_notes():
            front = {str(k).casefold(): v for k, v in note.front.items()}
            raw = front.get("id")
            if raw is None or raw == "":
                ident = note.name
                if note.kind in ("class", "property"):
                    self.errors.append(f"{note.path}: id: class and property notes need an id")
                else:
                    self.warnings.append(f"no id: {note.path}")
            else:
                ident = str(raw) if isinstance(raw, (str, int)) and not isinstance(raw, bool) else ""
                if not ID_PATTERN.fullmatch(ident):
                    self.errors.append(f"{note.path}: invalid id {raw!r}")
                    ident = note.name
                elif ident != note.name:
                    self.warnings.append(f"id differs from file name: {note.path}")
            seen.setdefault(ident.casefold(), []).append(note.path)
            self.idents[note.path] = ident
            self.iris[note.path] = KB[iri_segment(ident)]
            if note.kind == "property":
                self.declared[ident.casefold()] = (note, ident)

            if note.kind in ("class", "property") and front.get("iri") not in (None, ""):
                external = expand(front["iri"])
                if external is None:
                    self.errors.append(f"{note.path}: iri: cannot expand {front['iri']!r}")
                else:
                    self.iris[note.path] = external
                    self.external.add(note.path)
            if note.kind == "property" and front.get("listiri") not in (None, ""):
                listed = expand(front["listiri"])
                if listed is None:
                    self.errors.append(f"{note.path}: listIri: cannot expand {front['listiri']!r}")
                else:
                    self.lists[note.path] = listed
        for ident, paths in seen.items():
            if len(paths) > 1:
                self.errors.append(f"duplicate id '{ident}': {', '.join(paths)}")
        # 평면 술어 하나에 목록 술어 하나 — 어긋나면 describe 가 남의 목록으로 값을 펼침
        curie = self.graph.namespace_manager.normalizeUri
        pairs = {(self.iris[path], listed) for path, listed in self.lists.items()}
        for side, other in ((0, 1), (1, 0)):
            grouped: dict[URIRef, set[URIRef]] = {}
            for pair in pairs:
                grouped.setdefault(pair[side], set()).add(pair[other])
            for iri, partners in sorted(grouped.items()):
                if len(partners) > 1:
                    names = ", ".join(sorted(curie(p) for p in partners))
                    self.errors.append(f"listIri: {curie(iri)} pairs with more than one property or list: {names}")

    def convert(self, note: Note) -> None:
        s = self.iri_of(note)
        # iri 로 외부 용어를 재사용한 노트는 그 용어에 대한 트리플을 만들지 않음 — 남의 어휘 재정의 방지
        add = (lambda triple: None) if note.path in self.external else self.graph.add
        self.seqs: dict[URIRef, list] = {}  # listIri -> members, 대소문자만 다른 키도 한 Seq 로
        keys = {str(k).casefold() for k in note.front}
        if "label" not in keys:
            # 라벨 없으면 출처가 밝힌 제목, 그것도 없으면 파일명
            title = next((v for k, v in note.front.items() if str(k).casefold() == "title"), None)
            if isinstance(title, str) and title:
                add((s, RDFS.label, Literal(title, lang=_lang(title))))
            else:
                add((s, RDFS.label, Literal(note.name)))
        if note.kind == "class":
            add((s, RDF.type, OWL.Class))

        for raw_key, value in note.front.items():
            key = str(raw_key)
            k = key.casefold()
            schema_only = (k == "iri" and note.kind != "entity") or (k == "listiri" and note.kind == "property")
            if k in IGNORED_KEYS or k == "id" or schema_only:
                continue
            if k == "type":
                if note.kind == "entity":
                    self.convert_type(note, s, value)
            elif k in ("label", "comment", "aliases"):
                self.convert_text(note, s, key, k, value, add)
            elif k in SCHEMA_KEYS[note.kind]:
                self.convert_schema(note, s, key, SCHEMA_KEYS[note.kind][k], value, add)
            elif k == "sources" and note.kind == "entity":
                if value not in (None, "", []):
                    self.with_sources.add(note.path)
                self.convert_sources(note, s, value)
            elif k in KIND_ONLY_KEYS:
                self.errors.append(f"{note.path}: {key}: not allowed on {note.kind} notes")
            else:
                self.convert_other(note, s, key, value, add)
        for listed, members in self.seqs.items():
            # 집합인 RDF 에서 순서·중복을 지키는 사본 — rdf:_n 이 노트 순서
            seq = BNode()
            add((s, listed, seq))
            add((seq, RDF.type, RDF.Seq))
            for n, obj in enumerate(members, 1):
                add((seq, URIRef(f"{RDF}_{n}"), obj))

    def convert_type(self, note: Note, s: URIRef, value) -> None:
        for item in _items(value):
            if item is None or item == "":
                continue
            found = self.target(note, "type", item)
            if found is _NOT_LINK:
                self.errors.append(
                    f"{note.path}: type: must be 'class', 'property' or links to class notes, got {item!r}"
                )
            elif found is not _BROKEN:
                self.graph.add((s, RDF.type, self.iri_of(found)))
                if found.kind != "class":
                    self.warnings.append(f"type links to non-class: {note.path}")

    def convert_text(self, note: Note, s: URIRef, key: str, k: str, value, add) -> None:
        predicate = {"label": RDFS.label, "comment": RDFS.comment, "aliases": SKOS.altLabel}[k]
        values = _items(value) if k == "aliases" else [value]
        for item in values:
            if item is None or item == "":
                continue
            if not isinstance(item, str):
                self.errors.append(f"{note.path}: {key}: must be text, got {item!r}")
                continue
            add((s, predicate, Literal(item, lang=_lang(item))))

    def convert_schema(self, note: Note, s: URIRef, key: str, predicate: URIRef, value, add) -> None:
        for item in _items(value):
            if item is None or item == "":
                continue
            found = self.target(note, key, item)
            if found is _BROKEN:
                continue
            if found is _NOT_LINK:
                external = expand(item)
                if external is None:
                    self.errors.append(f"{note.path}: {key}: expected a link, CURIE or IRI, got {item!r}")
                else:
                    add((s, predicate, external))
            elif found.kind is None:
                self.errors.append(f"{note.path}: {key}: link target is not a graph note: {found.path}")
            else:
                add((s, predicate, self.iri_of(found)))

    def is_reference(self, note: Note) -> bool:
        """An entity typed by the class note whose id is Reference."""
        if note.kind != "entity":
            return False
        for item in _items(prop(note.front, "type")):
            ref = parse_link(item)
            found = self.vault.resolve(ref, note) if ref else None
            if isinstance(found, Note) and found.kind == "class" and self.idents.get(found.path, "").casefold() == "reference":
                return True
        return False

    def convert_sources(self, note: Note, s: URIRef, value) -> None:
        for item in _items(value):
            if item is None or item == "":
                continue
            found = self.target(note, "sources", item)
            if found is _NOT_LINK:
                self.errors.append(f"{note.path}: sources: must be links, got {item!r}")
            elif found is not _BROKEN and not self.is_reference(found):
                self.errors.append(f"{note.path}: sources: not a reference note: {found.path}")
            elif found is not _BROKEN:
                self.graph.add((s, PROV.wasDerivedFrom, self.iri_of(found)))

    def convert_other(self, note: Note, s: URIRef, key: str, value, add) -> None:
        """A link value becomes a relation, any other value an attribute."""
        declared = self.declared.get(key.casefold())
        if declared is not None:
            canonical, predicate = declared[1], self.iri_of(declared[0])
        else:
            segment = iri_segment(key)
            canonical, predicate = key, KB[segment]
            if segment != key:
                self.encoded.add(key)
        use = self.usage.setdefault(canonical, {"notes": [], "link": False, "literal": False, "declared": declared})
        if note.path not in use["notes"]:
            use["notes"].append(note.path)

        members = []
        for item in _items(value):
            if item is None or item == "":
                continue
            if isinstance(item, (dict, list)):
                self.warnings.append(f"unsupported value for '{key}' in {note.path}, skipped")
                continue
            found = self.target(note, key, item)
            if found is _BROKEN:
                continue
            if found is _NOT_LINK:
                members.append(_literal(item))
                use["literal"] = True
            else:
                members.append(self.iri_of(found))
                use["link"] = True
                if found.kind is None:
                    self.untyped.add(found.path)
        for obj in members:
            add((s, predicate, obj))
        listed = self.lists.get(declared[0].path) if declared is not None else None
        if listed is not None and members:
            self.seqs.setdefault(listed, []).extend(members)

    def range_type(self, note: Note) -> URIRef | None:
        """Property type implied by the first range value, if any."""
        front = {str(k).casefold(): v for k, v in note.front.items()}
        for item in _items(front.get("range")):
            if item is None or item == "":
                continue
            ref = parse_link(item)
            if ref is not None:
                found = self.vault.resolve(ref, note)
                return OWL.ObjectProperty if not isinstance(found, str) else None
            iri = expand(item)
            if iri is None:
                return None
            datatype = str(iri).startswith(str(XSD)) or iri == RDFS.Literal
            return OWL.DatatypeProperty if datatype else OWL.ObjectProperty
        return None

    def finish(self) -> None:
        for note, ident in self.declared.values():
            if note.path in self.external:
                continue
            kind = self.range_type(note)
            if kind is None:
                use = self.usage.get(ident, {})
                if use.get("link") and not use.get("literal"):
                    kind = OWL.ObjectProperty
                elif use.get("literal") and not use.get("link"):
                    kind = OWL.DatatypeProperty
                else:
                    kind = RDF.Property
                    self.warnings.append(f"rdf:Property: {ident} (unused, or used both as relation and attribute)")
            self.graph.add((self.iri_of(note), RDF.type, kind))

        for canonical, use in sorted(self.usage.items()):
            if use["declared"] is None:
                self.warnings.append(
                    f"undeclared key '{canonical}' ({len(use['notes'])} uses, e.g. {use['notes'][0]})"
                )
            if use["link"] and use["literal"]:
                self.warnings.append(f"mixed key '{canonical}' used as relation and attribute")

        groups: dict[str, set[str]] = {}
        for spelling in {*self.usage, *(ident for _, ident in self.declared.values())}:
            groups.setdefault(_normalized(spelling), set()).add(spelling)
        for group in sorted(groups.values(), key=sorted):
            if len(group) > 1:
                self.warnings.append(f"possible duplicate keys: {', '.join(sorted(group))}")

        self.warnings += [f"percent-encoded key '{key}'" for key in sorted(self.encoded)]
        self.warnings += [f"untyped link target: {path}" for path in sorted(self.untyped)]
        for note in self.vault.graph_notes():
            if note.kind != "entity" or note.path in self.with_sources:
                continue
            if self.is_reference(note):
                continue
            self.warnings.append(f"no sources: {note.path}")

    def merge_turtle(self, root: Path, tracked_only: bool) -> None:
        for rel in vault_files(root, ".ttl", tracked_only):
            if not rel.startswith("ontology/") or rel.startswith("ontology/shapes/"):
                continue
            path = root / rel
            module = Graph()
            try:
                module.parse(path, format="turtle")
            except Exception as exc:  # rdflib raises several unrelated parser exception types
                self.errors.append(f"{rel}: Turtle parse error: {exc}".replace("\n", " "))
                continue
            self.graph += module


def build(root: Path, tracked_only: bool = False, overlay: dict[str, str] | None = None) -> Build:
    root = Path(root)
    vault = load_vault(root, tracked_only, overlay)
    converter = _Converter(vault)
    converter.assign_iris()
    for note in vault.graph_notes():
        converter.convert(note)
    converter.finish()
    converter.merge_turtle(root, tracked_only)
    notes = {converter.iri_of(note): note for note in vault.graph_notes()}
    lists = {converter.iris[path]: listed for path, listed in converter.lists.items()}
    return Build(converter.graph, vault.errors + converter.errors, converter.warnings, notes, lists)

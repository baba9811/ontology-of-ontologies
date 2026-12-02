"""Build an RDF graph from vault notes plus hand-written Turtle modules."""

import re
from dataclasses import dataclass
from pathlib import Path

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, PROV, RDF, RDFS, SKOS

from kg.notes import Note, Vault, load_vault, parse_link

BASE = "https://kyubum-ontology.example/"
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
    "kb": BASE,
}
ID_PATTERN = re.compile(r'[^\s#/?%<>"{}|\\^`\[\]]+')
_FORBIDDEN = re.compile(r'[\s#/?%<>"{}|\\^`\[\]]')
_HTTP_IRI = re.compile(r"https?://\S+")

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
    "property": {*SCHEMA_KEYS["property"], "iri"},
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


@dataclass
class Build:
    graph: Graph
    errors: list[str]
    warnings: list[str]


class _Converter:
    def __init__(self, vault: Vault):
        self.vault = vault
        self.graph = Graph()
        for prefix, namespace in PREFIXES.items():
            self.graph.namespace_manager.bind(prefix, namespace, override=True)
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.iris: dict[str, URIRef] = {}
        self.external: set[str] = set()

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
            self.iris[note.path] = KB[iri_segment(ident)]

            if note.kind in ("class", "property") and front.get("iri") not in (None, ""):
                external = expand(front["iri"])
                if external is None:
                    self.errors.append(f"{note.path}: iri: cannot expand {front['iri']!r}")
                else:
                    self.iris[note.path] = external
                    self.external.add(note.path)
        for ident, paths in seen.items():
            if len(paths) > 1:
                self.errors.append(f"duplicate id '{ident}': {', '.join(paths)}")

    def convert(self, note: Note) -> None:
        s = self.iri_of(note)
        # iri 로 외부 용어를 재사용한 노트는 그 용어에 대한 트리플을 만들지 않음 — 남의 어휘 재정의 방지
        add = (lambda triple: None) if note.path in self.external else self.graph.add
        keys = {str(k).casefold() for k in note.front}
        if "label" not in keys:
            add((s, RDFS.label, Literal(note.name)))
        if note.kind == "class":
            add((s, RDF.type, OWL.Class))

        for raw_key, value in note.front.items():
            key = str(raw_key)
            k = key.casefold()
            if k in IGNORED_KEYS or k == "id" or (k == "iri" and note.kind != "entity"):
                continue
            if k == "type":
                if note.kind == "entity":
                    self.convert_type(note, s, value)
            elif k in ("label", "comment", "aliases"):
                self.convert_text(note, s, key, k, value, add)
            elif k in SCHEMA_KEYS[note.kind]:
                self.convert_schema(note, s, key, SCHEMA_KEYS[note.kind][k], value, add)
            elif k == "sources" and note.kind == "entity":
                self.convert_sources(note, s, value)
            elif k in KIND_ONLY_KEYS:
                self.errors.append(f"{note.path}: {key}: not allowed on {note.kind} notes")
            else:
                self.convert_other(note, s, key, value)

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

    def convert_sources(self, note: Note, s: URIRef, value) -> None:
        for item in _items(value):
            if item is None or item == "":
                continue
            found = self.target(note, "sources", item)
            if found is _NOT_LINK:
                self.errors.append(f"{note.path}: sources: must be links, got {item!r}")
            elif found is not _BROKEN:
                self.graph.add((s, PROV.wasDerivedFrom, self.iri_of(found)))

    def convert_other(self, note: Note, s: URIRef, key: str, value) -> None:
        """Relations and attributes."""

    def merge_turtle(self, root: Path) -> None:
        shapes = root / "ontology" / "shapes"
        for path in sorted((root / "ontology").glob("**/*.ttl")):
            if shapes in path.parents:
                continue
            module = Graph()
            try:
                module.parse(path, format="turtle")
            except Exception as exc:  # rdflib raises several unrelated parser exception types
                self.errors.append(f"{path.relative_to(root)}: Turtle parse error: {exc}".replace("\n", " "))
                continue
            self.graph += module


def build(root: Path, tracked_only: bool = False) -> Build:
    root = Path(root)
    vault = load_vault(root, tracked_only)
    converter = _Converter(vault)
    converter.assign_iris()
    for note in vault.graph_notes():
        converter.convert(note)
    converter.merge_turtle(root)
    return Build(converter.graph, vault.errors + converter.errors, converter.warnings)

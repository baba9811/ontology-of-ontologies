"""Validated writes: apply a change set of note creations and key edits only if the whole vault stays clean."""

import bisect
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from kg.notes import DELETE, Note, Vault, join_note, load_vault, parse_link, patch_front_matter, split_note
from kg.rdf import ID_PATTERN

# 이름·값 노출 없이 패턴 이름만 보고 — 사람 이름은 못 잡음
SENSITIVE = (
    ("email address", re.compile(r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")),
    ("phone number", re.compile(
        r"(?<![\d+])(?:0\d{1,2}[- .]\d{3,4}[- .]\d{4}|\+\d{1,3}[- ]?\d{1,4}[- ]\d{3,4}[- ]\d{4})(?!\d)"
    )),
    ("resident registration number", re.compile(r"(?<!\d)\d{6}-[1-4]\d{6}(?!\d)")),
    ("card number", re.compile(r"(?<!\d)(?:\d{4}[- ]){3}\d{4}(?!\d)|(?<!\d)\d{16}(?!\d)")),
    ("access key", re.compile(
        r"AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{36,}|github_pat_\w{22,}|sk-[\w-]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
    )),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("credential assignment", re.compile(r"(?i)\b(?:password|passwd|secret|token|api[_ -]?key)\s*[:=]\s*\S+")),
)


def find_sensitive(text: str) -> list[str]:
    """Names of the personal-data or secret patterns found in text."""
    return [name for name, pattern in SENSITIVE if pattern.search(text)]


# ---- 변경 묶음 → 노트 텍스트 ----

FOLDERS = {
    "class": "ontology/classes",
    "property": "ontology/properties",
    "entity": "entities",
    "reference": "references",
}
_KEBAB = r"[a-z0-9]+(?:-[a-z0-9]+)*"
NAMES = {
    "class": re.compile(r"[A-Z][A-Za-z0-9]*"),
    "property": re.compile(r"[a-z][A-Za-z0-9]*"),
    "entity": re.compile(rf"{_KEBAB}|\S*[가-힣]\S*"),
    "reference": re.compile(_KEBAB),
}
NAME_RULES = {
    "class": "UpperCamelCase",
    "property": "lowerCamelCase",
    "entity": "kebab-case or Korean, no spaces",
    "reference": "kebab-case",
}


class Change(BaseModel):
    """One note to create or update. Values use the vault's notation: links are "[[name]]"."""

    note: str = Field(description="create: the new note's name, which is also its id and file name; "
                                  "update: an existing note's name or [[name]]")
    create: Literal["reference", "entity", "class", "property"] | None = Field(
        None, description="kind of note to create; omit to update an existing note")
    group: str | None = Field(None, description="reference create only: existing folder under references/, "
                                                "e.g. standards")
    set: dict[str, Any] = Field(default_factory=dict, description='keys to replace with these values; null '
                                'deletes the key; links as "[[name]]"; never id')
    add: dict[str, list[Any]] = Field(default_factory=dict, description="values to add to list keys when absent")
    remove: dict[str, list[Any]] = Field(default_factory=dict, description="values to remove from list keys")
    source: str | None = Field(None, description="reference note backing new facts on an entity, [[name]] or "
                                                 "name; required for entity facts, added to sources")
    body: str | None = Field(None, description="the whole Markdown body; omit on update to keep the body")


class WriteError(ValueError):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


@dataclass
class Proposal:
    texts: dict[str, str]  # 경로 -> 새 노트 텍스트
    originals: dict[str, str | None]  # 경로 -> 읽은 텍스트, 생성은 None
    similar: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _name(ref: str) -> str:
    link = parse_link(ref)
    return link.target if link else ref.strip()


def _items(value) -> list:
    if value is None or value == "":
        return []
    return list(value) if isinstance(value, list) else [value]


def _same(a, b, vault: Vault, note: Note | None) -> bool:
    """Links match by the note they resolve to, other values by text."""
    la, lb = parse_link(a), parse_link(b)
    if la is None or lb is None:
        return la is None and lb is None and str(a) == str(b)
    if note is not None:
        ta, tb = vault.resolve(la, note), vault.resolve(lb, note)
        if isinstance(ta, Note) and isinstance(tb, Note):
            return ta.path == tb.path
    return la.target.casefold() == lb.target.casefold()


def _key(mapping: dict, key: str) -> str | None:
    if key in mapping:
        return key
    return next((k for k in mapping if k.casefold() == key.casefold()), None)


def _add(values: list, new, vault: Vault, note: Note | None) -> list:
    if any(_same(v, new, vault, note) for v in values):
        return values
    order = lambda v: str(v).casefold()  # noqa: E731
    if values == sorted(values, key=order):
        bisect.insort(values, new, key=order)
    else:
        values.append(new)
    return values


def _body(text: str) -> str:
    lines = [line.rstrip() for line in text.strip("\n").splitlines()]
    return "\n" + "\n".join(lines) + "\n" if any(lines) else ""


def _is_reference_type(value) -> bool:
    return any((link := parse_link(item)) and link.target.casefold() == "reference" for item in _items(value))


def _target(root: Path, vault: Vault, change: Change, problems: list[str]) -> tuple[str, str, Note | None] | None:
    """(path, kind, existing note) of a change, or None after logging why not."""
    who = change.note
    if change.create:
        kind, name = change.create, change.note
        if not NAMES[kind].fullmatch(name) or not ID_PATTERN.fullmatch(name):
            problems.append(f"{who}: name must be {NAME_RULES[kind]} — it becomes the id and file name")
            return None
        folder = FOLDERS[kind]
        if kind == "reference":
            if not change.group or not (root / folder / change.group).is_dir() or "/" in change.group:
                groups = sorted(p.name for p in (root / folder).iterdir() if p.is_dir()) if (root / folder).is_dir() else []
                problems.append(f"{who}: group must be an existing folder under references/: {', '.join(groups)}")
                return None
            folder = f"{folder}/{change.group}"
        elif change.group:
            problems.append(f"{who}: group is only for creating references")
            return None
        same = [n for n in vault.notes if n.name.casefold() == name.casefold()]
        if same:
            problems.append(f"{who}: a note with this name exists: {same[0].path} — update it instead")
            return None
        return f"{folder}/{name}.md", kind, None
    if change.group:
        problems.append(f"{who}: group is only for creating references")
        return None
    name = _name(change.note)
    found = [n for n in vault.notes if n.name.casefold() == name.casefold()]
    if len(found) != 1:
        problems.append(f"{who}: no note named {name}" if not found else f"{who}: ambiguous name {name}")
        return None
    note = found[0]
    kind = next((k for k, folder in FOLDERS.items() if note.path.startswith(folder + "/")), None)
    if kind is None or note.kind is None:
        problems.append(f"{who}: {note.path} is not a graph note under {', '.join(FOLDERS.values())}/")
        return None
    return note.path, kind, note


def _edit(change: Change, kind: str, note: Note | None, current: dict, vault: Vault, problems: list[str]) -> dict:
    """The note's front matter after the change."""
    who = change.note
    state = dict(current)
    if change.create:
        name = change.note
        fixed = {"class": "class", "property": "property"}.get(kind)
        start = {"type": fixed} if fixed else {}
        if kind == "reference":
            start["type"] = "[[Reference]]"
        if "type" in change.set and not fixed:
            start["type"] = change.set["type"]
        state = {**start, "id": name}
    if change.remove and change.create:
        problems.append(f"{who}: remove is only for updates")
    facts, touched = set(), set()  # facts: set·add 한 키 — 출처 필요, touched: 삭제 포함
    for key, value in change.set.items():
        if key.casefold() == "id":
            problems.append(f"{who}: id never changes — it is the note's IRI")
            continue
        if change.create and key.casefold() == "type" and kind != "entity":
            if kind in ("class", "property") or value is None:
                problems.append(f"{who}: type of a {kind} note is set by the tool")
            continue
        existing = _key(state, key) or key
        facts.add(existing.casefold())
        if value is None:
            state.pop(existing, None)
        else:
            state[existing] = value
    for key, values in change.add.items():
        existing = _key(state, key) or key
        facts.add(existing.casefold())
        current_values = _items(state.get(existing))
        for value in values:
            current_values = _add(current_values, value, vault, note)
        state[existing] = current_values
    for key, values in change.remove.items():
        existing = _key(state, key)
        if existing is None:
            problems.append(f"{who}: no key {key}; keys: {', '.join(map(str, state))}")
            continue
        touched.add(existing.casefold())
        current_values = _items(state[existing])
        for value in values:
            hit = next((i for i, v in enumerate(current_values) if _same(v, value, vault, note)), None)
            if hit is None:
                problems.append(f"{who}: {existing} has no value {value!r}; current: {current_values!r}")
            else:
                current_values.pop(hit)
        if current_values:
            state[existing] = current_values
        else:
            state.pop(existing)

    touched |= facts
    type_key = _key(state, "type")
    new_type = state.get(type_key) if type_key else None
    if kind in ("class", "property"):
        if str(new_type) != kind or ("type" in touched and not change.create):
            problems.append(f"{who}: type of a {kind} note never changes")
    elif kind == "entity":
        items = _items(new_type)
        if not items:
            problems.append(f"{who}: an entity needs type, links to class notes")
        elif any(str(i) in ("class", "property") for i in items) or _is_reference_type(new_type):
            problems.append(f"{who}: an entity type may not be class, property or [[Reference]] — "
                            "create a reference note instead")
    elif not _is_reference_type(new_type):
        problems.append(f"{who}: a reference note keeps [[Reference]] in its type")

    if kind == "entity":
        if facts - {"sources"}:
            if not change.source:
                problems.append(f"{who}: entity facts need source, the reference note that backs them")
            else:
                key = _key(state, "sources") or "sources"
                state[key] = _add(_items(state.get(key)), f"[[{_name(change.source)}]]", vault, note)
        if not _items(state.get(_key(state, "sources") or "sources")):
            problems.append(f"{who}: an entity needs at least one source")
    return state


def propose(root: Path, changes: list[Change]) -> Proposal:
    """Note texts after the change set; WriteError lists every shape, key and source problem."""
    root = Path(root)
    vault = load_vault(root)
    problems: list[str] = []
    texts: dict[str, str] = {}
    originals: dict[str, str | None] = {}
    for change in changes:
        target = _target(root, vault, change, problems)
        if target is None:
            continue
        path, kind, note = target
        if path.casefold() in {p.casefold() for p in texts}:
            problems.append(f"{change.note}: {path} is changed twice in one set — merge the changes")
            continue
        original = None if note is None else (root / path).read_text(encoding="utf-8")
        try:
            bom, front, body = ("", "", "") if original is None else split_note(original)
            current = (yaml.safe_load(front) or {}) if front.strip() else {}
        except (ValueError, yaml.YAMLError) as exc:
            problems.append(f"{change.note}: cannot read {path}: {exc}")
            continue
        before = len(problems)
        state = _edit(change, kind, note, {str(k): v for k, v in current.items()}, vault, problems)
        if len(problems) > before:
            continue
        updates = {k: v for k, v in state.items() if k not in current or current[k] != v}
        updates.update({k: DELETE for k in current if str(k) not in state})
        try:
            new_front = patch_front_matter(front, updates)
        except ValueError as exc:
            problems.append(f"{change.note}: {exc}")
            continue
        texts[path] = join_note(bom, new_front, body if change.body is None else _body(change.body))
        originals[path] = original
    if problems:
        raise WriteError(problems)
    return Proposal(texts, originals)

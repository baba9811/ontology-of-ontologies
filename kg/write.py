"""Validated writes: apply a change set of note creations and key edits only if the whole vault stays clean."""

import bisect
import difflib
import fcntl
import os
import posixpath
import re
import tempfile
import unicodedata
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from kg.notes import (
    _SCHEME,
    DELETE,
    Note,
    Vault,
    join_note,
    load_vault,
    parse_link,
    patch_front_matter,
    prop,
    read_front_matter,
    split_note,
)
from kg.rdf import ID_PATTERN
from kg.shapes import validate
from kg.sparql import check_examples
from lint.references import check_props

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
                                'deletes the key; links as "[[name]]"; YYYY-MM-DD strings become dates; never id')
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


def _eq(a, b) -> bool:
    """YAML values equal in type and value — `True` is not `1`, `1.1` is not `"1.1"`."""
    return repr(a) == repr(b)


def _typed(value):
    """A `YYYY-MM-DD` string becomes a date, as Obsidian writes date properties; JSON has no date type."""
    if isinstance(value, list):
        return [_typed(v) for v in value]
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return value
    return value


def _same(a, b, vault: Vault, note: Note | None) -> bool:
    """Links match by the note they resolve to, other values by type and value."""
    la, lb = parse_link(a), parse_link(b)
    if la is None or lb is None:
        return la is None and lb is None and _eq(a, b)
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


def _groups(root: Path) -> list[str]:
    """Folders under references/ a reference may be created in: real, not hidden, not symlinked."""
    base = root / FOLDERS["reference"]
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith("."))


def _target(root: Path, vault: Vault, change: Change, problems: list[str]) -> tuple[str, str, Note | None] | None:
    """(path, kind, existing note) of a change, or None after logging why not."""
    target = _locate(root, vault, change, problems)
    if target and not (root / target[0]).parent.resolve().is_relative_to(root.resolve()):
        problems.append(f"{change.note}: {target[0]} resolves outside the vault")
        return None
    return target


def _locate(root: Path, vault: Vault, change: Change, problems: list[str]) -> tuple[str, str, Note | None] | None:
    who = change.note
    if change.create:
        kind, name = change.create, change.note
        if not NAMES[kind].fullmatch(name) or not ID_PATTERN.fullmatch(name):
            problems.append(f"{who}: name must be {NAME_RULES[kind]} — it becomes the id and file name")
            return None
        folder = FOLDERS[kind]
        if kind == "reference":
            groups = _groups(root)
            if change.group not in groups:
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
    id_before = state.get(_key(state, "id") or "id")
    if change.remove and change.create:
        problems.append(f"{who}: remove is only for updates")
    facts, touched = set(), set()  # facts: set·add 한 키 — 출처 필요, touched: 삭제 포함
    for key, value in change.set.items():
        value = _typed(value)
        if key.casefold() == "id":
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
        for value in _typed(values):
            current_values = _add(current_values, value, vault, note)
        state[existing] = current_values
    for key, values in change.remove.items():
        existing = _key(state, key)
        if existing is None:
            problems.append(f"{who}: no key {key}; keys: {', '.join(map(str, state))}")
            continue
        touched.add(existing.casefold())
        current_values = _items(state[existing])
        for value in _typed(values):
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
    if "id" in {k.casefold() for k in change.set} or not _eq(state.get(_key(state, "id") or "id"), id_before):
        problems.append(f"{who}: id never changes — it is the note's IRI")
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
        sources = _items(state.get(_key(state, "sources") or "sources"))
        if not any(parse_link(s) for s in sources):
            problems.append(f"{who}: an entity needs at least one source")
        elif not all(parse_link(s) for s in sources):
            problems.append(f"{who}: sources holds only links to reference notes")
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
        try:
            original = None if note is None else _read(root / path)
            if original and "\r" in original:
                problems.append(f"{change.note}: {path} has CRLF line endings — only LF notes can be patched")
                continue
            bom, front, body = ("", "", "") if original is None else split_note(original)
            current = (yaml.safe_load(front) or {}) if front.strip() else {}
        except (ValueError, yaml.YAMLError) as exc:
            problems.append(f"{change.note}: cannot read {path}: {exc}")
            continue
        before = len(problems)
        state = _edit(change, kind, note, {str(k): v for k, v in current.items()}, vault, problems)
        if len(problems) > before:
            continue
        updates = {k: v for k, v in state.items() if k not in current or not _eq(current[k], v)}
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


# ---- 겹친 볼트 전체 검사 ----


def _norm(text) -> str:
    return unicodedata.normalize("NFC", str(text)).casefold().strip()


def _kind_of(path: str) -> str | None:
    return next((k for k, folder in FOLDERS.items() if path.startswith(folder + "/")), None)


def _names(name: str, front: dict) -> list[tuple[str, str]]:
    """(field, normalized text) a note can be found by: file name, id, label, title, aliases."""
    fields = [("file", name), ("id", prop(front, "id")), ("label", prop(front, "label")),
              ("title", prop(front, "title"))]
    fields += [("alias", a) for a in _items(prop(front, "aliases"))]
    return [(f, _norm(v)) for f, v in fields if isinstance(v, (str, int)) and _norm(v)]


def _url(value) -> str:
    text = _norm(value)
    text = re.sub(r"^https?://", "", text).removeprefix("www.")
    return text.rstrip("/")


def _doi(value) -> str:
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", _norm(value))


def _pairs(key: str, value):
    """`key: value` lines of every scalar, so a key like password counts and numbers are scanned too."""
    if isinstance(value, list):
        for item in value:
            yield from _pairs(key, item)
    elif isinstance(value, dict):
        for inner, item in value.items():
            yield from _pairs(str(inner), item)
    elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
        yield f"{key}: {value}"


def _sensitive(changes: list[Change]) -> list[str]:
    problems = []
    for change in changes:
        values = [*change.set.items(), *change.add.items()]
        texts = [line for key, value in values for line in _pairs(key, value)] + [change.body or ""]
        found = sorted({name for text in texts for name in find_sensitive(text)})
        problems += [f"{change.note}: looks like personal data or a secret ({name}) — remove it" for name in found]
    return problems


def _duplicates(overlay: Vault, proposal: Proposal, changes: list[Change], problems: list[str]) -> None:
    """Each created note against every other note as it will be after the set."""
    created = [(c, p) for c, p in zip(changes, proposal.texts) if c.create]
    existing = [(n.path, _kind_of(n.path), n.front, _names(n.name, n.front)) for n in overlay.graph_notes()]
    existing = [e for e in existing if e[1]]
    for change, path in created:
        front = read_front_matter(proposal.texts[path])
        mine = {text for _, text in _names(change.note, front)}
        others = [e for e in existing if e[0] != path]
        for other_path, kind, other_front, names in others:
            hit = next(((f, text) for f, text in names if text in mine), None)
            if hit and kind == change.create:
                problems.append(f"{change.note}: same name as {other_path} ({hit[0]} {hit[1]!r}) — "
                                "update that note instead, or name it apart")
                continue
            if change.create == "reference" and kind == "reference":
                for key, norm in (("doi", _doi), ("url", _url)):
                    a, b = prop(front, key), prop(other_front, key)
                    if a and b and norm(a) == norm(b):
                        problems.append(f"{change.note}: same {key} as {other_path} — update that note instead")
            partial = hit or next(((f, text) for f, text in names for m in mine
                                   if min(len(text), len(m)) >= 4 and (text in m or m in text)), None)
            if partial and len(proposal.similar) < 10:
                label = prop(other_front, "label") or prop(other_front, "title") or posixpath.basename(other_path)[:-3]
                proposal.similar.append({"note": other_path, "label": label, "matched": partial[0]})


# 인라인 링크와 선택적 제목 — 참조식 링크는 커밋 시 lychee 몫
_BODY_LINK = re.compile(r"!?\[[^\[\]]*\]\(\s*(<[^<>]+>|[^()\s]+)(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^()]*\)))?\s*\)")


def _links(root: Path, path: str, body: str, texts: dict[str, str]) -> list[str]:
    problems = []
    if "[[" in body:
        problems.append(f"{path}: body has a [[wikilink]] — use a relative Markdown link")
    for match in _BODY_LINK.finditer(body):
        target = match.group(1).strip("<>")
        if _SCHEME.match(target) or target.startswith("#"):
            continue
        rel = posixpath.normpath(posixpath.join(posixpath.dirname(path), target.split("#", 1)[0]))
        if rel not in texts and not (root / rel).is_file():
            problems.append(f"{path}: body link {target} points to no file")
    return problems


def check(root: Path, changes: list[Change]) -> Proposal:
    """propose plus every vault-wide check; WriteError lists all problems found."""
    root = Path(root)
    problems = _sensitive(changes)
    if problems:
        raise WriteError(problems)  # 다른 검사 메시지가 값을 되풀이하기 전에 멈춤
    proposal = propose(root, changes)

    overlay = load_vault(root, overlay=proposal.texts)
    _duplicates(overlay, proposal, changes, problems)
    by_path = {n.path: n for n in overlay.notes}
    for change, path in zip(changes, proposal.texts):
        note = by_path[path]
        if _kind_of(path) in ("entity", "reference"):
            for item in _items(prop(note.front, "type")):
                link = parse_link(item)
                found = overlay.resolve(link, note) if link else None
                if not isinstance(found, Note) or found.kind != "class":
                    problems.append(f"{change.note}: type {item!r} is not a class note")
                elif _kind_of(path) == "entity" and found.name.casefold() == "reference":
                    problems.append(f"{change.note}: an entity type may not be [[Reference]] — "
                                    "create a reference note instead")
        if change.body is not None:
            problems += _links(root, path, split_note(proposal.texts[path])[2], proposal.texts)
        if path.startswith("references/"):
            problems += check_props(note.front, path)
    if problems:
        raise WriteError(problems)

    built = validate(root, overlay=proposal.texts)
    errors = built.errors or check_examples(built.graph, root)
    if errors:
        raise WriteError([f"vault check: {e}" for e in errors])
    proposal.warnings = [w for w in built.warnings if any(path in w for path in proposal.texts)]
    return proposal


# ---- 쓰기: 디렉터리 잠금 아래 전부 쓰거나 전부 되돌림 ----


def _diff(proposal: Proposal) -> str:
    parts = []
    for path in sorted(proposal.texts):
        old = proposal.originals[path]
        parts += difflib.unified_diff(
            (old or "").splitlines(keepends=True), proposal.texts[path].splitlines(keepends=True),
            fromfile="/dev/null" if old is None else f"a/{path}", tofile=f"b/{path}",
        )
    return "".join(parts)


def _read(path: Path) -> str | None:
    """Raw text, line endings untouched; None when absent."""
    return path.read_bytes().decode("utf-8") if path.exists() else None


def _commit(root: Path, proposal: Proposal) -> None:
    staged: dict[str, str] = {}  # 경로 -> 같은 폴더의 임시 파일
    try:
        for path in sorted(proposal.texts):
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            mode = target.stat().st_mode & 0o777 if target.exists() else 0o644
            fd, staged[path] = tempfile.mkstemp(dir=target.parent, prefix=".kg-write-", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                handle.write(proposal.texts[path])
            os.chmod(staged[path], mode)
        # 전부 스테이징한 뒤 재확인 — 잠금을 모르는 편집기와 겹치는 창은 교체 직전 순간만 남음
        for path, original in proposal.originals.items():
            if _read(root / path) != original:
                raise WriteError([f"{path}: changed since read — retry the write"])
        _publish(root, proposal, staged)
    finally:
        for tmp in staged.values():
            Path(tmp).unlink(missing_ok=True)


def _publish(root: Path, proposal: Proposal, staged: dict[str, str]) -> None:
    """Swap staged files in; on failure put every original back by rename, never by rewriting."""
    done: list[tuple[str, str | None]] = []  # (경로, 원본 하드링크) — 생성은 None
    try:
        for path, tmp in staged.items():
            target = root / path
            if proposal.originals[path] is None:
                try:
                    os.link(tmp, target)  # 그사이 생긴 파일은 덮지 않음
                except FileExistsError:
                    raise WriteError([f"{path}: changed since read — retry the write"]) from None
                done.append((path, None))
            else:
                backup = str(target.parent / f".kg-write-{uuid.uuid4().hex}.bak")
                os.link(target, backup)  # 원본 inode 보존 — 복구에 추가 공간 불필요
                done.append((path, backup))
                os.replace(tmp, target)
    except BaseException as exc:
        lost = []
        for path, backup in reversed(done):
            try:
                if backup is None:
                    (root / path).unlink(missing_ok=True)
                else:
                    os.replace(backup, root / path)
                    Path(backup).unlink(missing_ok=True)  # 교체 전 실패 시 같은 inode끼리 rename은 무동작
            except OSError:
                lost.append(f"{path} (original kept as {backup})" if backup else path)
        if lost:
            raise WriteError([f"write failed ({exc}) and could not restore: {', '.join(lost)}"]) from exc
        raise
    for _, backup in done:
        if backup:
            Path(backup).unlink(missing_ok=True)


def write(root: Path, changes: list[Change], dry_run: bool = False) -> dict:
    """Validate the change set against the whole vault, then write every file or none."""
    root = Path(root)
    # 볼트 디렉터리 flock — 같은 체크아웃의 스레드·프로세스를 직렬화, 잠금 파일 없음
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        proposal = check(root, changes)
        if not dry_run:
            _commit(root, proposal)
    finally:
        os.close(fd)
    return {
        "dry_run": dry_run,
        "created": sorted(p for p, old in proposal.originals.items() if old is None),
        "updated": sorted(p for p, old in proposal.originals.items() if old is not None),
        "diff": _diff(proposal),
        "similar": proposal.similar,
        "warnings": proposal.warnings,
    }

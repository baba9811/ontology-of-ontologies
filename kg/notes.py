"""Scan vault notes, read their front matter and resolve links between them."""

import os
import posixpath
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

import yaml

EXCLUDED = ("node_modules", "docs/superpowers")
NON_GRAPH = ("templates", "docs", "inbox")

_CLOSING = re.compile(r"^---[ \t]*(?:\n|$)", re.M)
_WIKI = re.compile(r"\[\[([^\[\]|#]+)(?:#[^\[\]|]*)?(?:\|[^\[\]]*)?\]\]")
_MARKDOWN = re.compile(r"\[[^\[\]]*\]\((<[^<>]+>|[^()\s]+)\)")
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")


def read_front_matter(text: str) -> dict | str:
    """Return the parsed front matter, or an error message."""
    text = text.removeprefix("﻿")
    if not text.startswith("---\n"):
        return "no YAML front matter"
    body = text[4:]
    closing = _CLOSING.search(body)
    if closing is None:
        return "front matter is not closed with ---"
    try:
        data = yaml.safe_load(body[: closing.start()])
    except Exception as exc:  # PyYAML 생성자는 YAMLError 외 ValueError 도 던짐 — 2026-11-31 같은 날짜
        return f"invalid YAML front matter: {exc}".replace("\n", " ")
    if data is None:
        return {}
    return data if isinstance(data, dict) else "front matter is not a mapping"


def prop(front: dict, name: str):
    """Value of a reserved key, matched with case ignored."""
    return next((v for k, v in front.items() if str(k).casefold() == name), None)


@dataclass(frozen=True)
class LinkRef:
    target: str
    markdown: bool


def parse_link(value: object) -> LinkRef | None:
    """Return the link when the whole value is one wikilink or Markdown link."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if match := _WIKI.fullmatch(text):
        target = match.group(1).strip()
        if target.lower().endswith(".md"):
            target = target[:-3]
        return LinkRef(target, False)
    if match := _MARKDOWN.fullmatch(text):
        target = match.group(1)
        if target.startswith("<"):
            target = target[1:-1]
        if _SCHEME.match(target):
            return None
        target = unquote(target.split("#", 1)[0])
        return LinkRef(target, True) if target else None
    return None


@dataclass
class Note:
    path: str
    name: str
    front: dict
    kind: str | None


def _top_dir(path: str) -> str:
    return path.split("/", 1)[0] if "/" in path else ""


def _skipped(path: str) -> bool:
    parts = path.split("/")
    if any(part.startswith(".") for part in parts[:-1]):
        return True
    return any(path == e or path.startswith(e + "/") for e in EXCLUDED)


@dataclass
class Vault:
    root: Path
    notes: list[Note]
    errors: list[str]
    _by_name: dict[str, list[Note]] = field(init=False, repr=False)
    _by_path: dict[str, Note] = field(init=False, repr=False)

    def __post_init__(self):
        self._by_name, self._by_path = {}, {}
        for note in self.notes:
            self._by_name.setdefault(note.name.casefold(), []).append(note)
            self._by_path[note.path.casefold()] = note

    def graph_notes(self) -> list[Note]:
        return [n for n in self.notes if n.kind is not None]

    def resolve(self, ref: LinkRef, source: Note) -> Note | str:
        """Return the target note, or an error message."""
        if ref.markdown:
            if not ref.target.lower().endswith(".md"):
                return f"link target is not a Markdown note: {ref.target}"
            path = posixpath.normpath(posixpath.join(posixpath.dirname(source.path), ref.target))
            found = self._by_path.get(path.casefold())
            matches = [found] if found else []
        elif "/" in ref.target:
            wanted = ref.target.casefold()
            matches = [
                n for n in self.notes
                if (stem := n.path[:-3].casefold()) == wanted or stem.endswith("/" + wanted)
            ]
        else:
            matches = self._by_name.get(ref.target.casefold(), [])
        if not matches:
            return f"dangling link: {ref.target}"
        if len(matches) > 1:
            return f"ambiguous link {ref.target}: {', '.join(n.path for n in matches)}"
        target = matches[0]
        if _top_dir(target.path) in NON_GRAPH:
            return f"link into {_top_dir(target.path)}/: {target.path}"
        return target


def _git_paths(root: Path, tracked_only: bool, suffix: str) -> list[str] | None:
    """Paths git knows about, or None when root is not in a work tree."""
    git = ["git", "-C", str(root)]
    try:
        inside = subprocess.run([*git, "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True)
    except FileNotFoundError:
        return None
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return None
    args = [*git, "ls-files", "-z", "--cached"]
    if not tracked_only:
        args += ["--others", "--exclude-standard"]
    out = subprocess.run([*args, "--", "*" + suffix], capture_output=True, check=True).stdout
    return sorted({p for p in out.decode("utf-8").split("\0") if p})


def _walk_paths(root: Path, suffix: str) -> list[str]:
    paths = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        rel_dir = "" if rel_dir == "." else rel_dir + "/"
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and not _skipped(rel_dir + d + "/x")]
        paths += [rel_dir + f for f in filenames if f.endswith(suffix)]
    return sorted(paths)


def vault_files(root: Path, suffix: str, tracked_only: bool = False) -> list[str]:
    """Vault paths ending in suffix: git's view when root is a work tree, else a walk."""
    root = Path(root)
    paths = _git_paths(root, tracked_only, suffix)
    if paths is None:
        paths = _walk_paths(root, suffix)
    # 작업 트리에서 지웠지만 아직 스테이징 안 된 추적 파일은 건너뜀
    return [p for p in paths if not _skipped(p) and (root / p).is_file()]


def _kind(path: str, front: dict) -> str | None:
    if _top_dir(path) in NON_GRAPH:
        return None
    value = prop(front, "type")
    if value is None or value == "" or value == []:
        return None
    if value in ("class", "property"):
        return value
    return "entity"


def load_vault(root: Path, tracked_only: bool = False, overlay: dict[str, str] | None = None) -> Vault:
    """Notes on disk; overlay maps vault paths to text that replaces or adds a note in memory only."""
    root = Path(root)
    overlay = overlay or {}
    notes, errors = [], []
    for path in sorted({*vault_files(root, ".md", tracked_only), *overlay}):
        try:
            text = overlay[path] if path in overlay else (root / path).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = None
        front = read_front_matter(text) if text is not None else "not UTF-8 text"
        if front == "no YAML front matter":
            front = {}
        elif isinstance(front, str):
            errors.append(f"{path}: {front}")
            front = {}
        name = posixpath.basename(path)[:-3]
        notes.append(Note(path, name, front, _kind(path, front)))

    groups: dict[str, list[Note]] = {}
    for note in notes:
        groups.setdefault(note.name.casefold(), []).append(note)
    for same in groups.values():
        if len(same) > 1:
            errors.append(f"duplicate note name '{same[0].name}': {', '.join(n.path for n in same)}")
    return Vault(root, notes, errors)

"""Check the required properties of reference notes. Usage: python -m lint.references FILE..."""

import datetime
import re
import sys
from pathlib import Path

import yaml

TIERS = {"primary", "peer-reviewed", "authoritative-doc", "secondary"}
REQUIRED = ("type", "title", "url", "tier", "verified", "checked")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _front_matter(text: str) -> dict | str:
    """Return the parsed front matter, or an error message."""
    if not text.startswith("---\n"):
        return "no YAML front matter"
    end = text.find("\n---", 4)
    if end == -1:
        return "front matter is not closed with ---"
    try:
        data = yaml.safe_load(text[4:end])
    except yaml.YAMLError as exc:
        return f"invalid YAML front matter: {exc}".replace("\n", " ")
    return data if isinstance(data, dict) else "front matter is not a mapping"


def _valid_date(value) -> bool:
    if isinstance(value, datetime.date):
        return True
    if isinstance(value, str) and ISO_DATE.fullmatch(value):
        try:
            datetime.date.fromisoformat(value)
            return True
        except ValueError:
            return False
    return False


def check_note(path: Path) -> list[str]:
    props = _front_matter(Path(path).read_text(encoding="utf-8"))
    if isinstance(props, str):
        return [f"{path}: {props}"]

    errors = [f"{path}: missing property '{key}'" for key in REQUIRED if props.get(key) in (None, "")]
    if errors:
        return errors

    if props["type"] != "reference":
        errors.append(f"{path}: type must be 'reference', got {props['type']!r}")
    if not str(props["url"]).startswith(("http://", "https://")):
        errors.append(f"{path}: url must start with http:// or https://")
    if props["tier"] not in TIERS:
        errors.append(f"{path}: tier must be one of {sorted(TIERS)}, got {props['tier']!r}")
    if not isinstance(props["verified"], bool):
        errors.append(f"{path}: verified must be true or false")
    if not _valid_date(props["checked"]):
        errors.append(f"{path}: checked must be a YYYY-MM-DD date")
    return errors


def main(argv: list[str] | None = None) -> int:
    errors = [e for arg in (sys.argv[1:] if argv is None else argv) for e in check_note(Path(arg))]
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

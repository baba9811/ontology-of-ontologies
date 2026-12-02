"""Build the knowledge graph from the vault and validate it against SHACL shapes. Usage: python -m lint.ontology [ROOT]"""

import sys
from pathlib import Path

from kg.shapes import validate


def check_vault(root: Path) -> list[str]:
    # 커밋 검사는 추적 파일만 — 커밋에 안 들어갈 새 노트·초안 .ttl 이 커밋을 막지 않게 함
    return validate(root, tracked_only=True).errors


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    errors = check_vault(Path(args[0] if args else "."))
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

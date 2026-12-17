"""Update a requirement row in docs/REQUIREMENTS_MATRIX.md.

Usage: python scripts/req_status.py REQ-ID "Statut" "files" "tests"
Columns: ID | Source | Description | Rôles | Priorité | Dépendances | Critères | Statut | Fichiers | Tests
"""

import sys
from pathlib import Path

MATRIX = Path(__file__).resolve().parent.parent / "docs" / "REQUIREMENTS_MATRIX.md"
STATUSES = {"Non commencé", "En cours", "Implémenté", "Testé", "Validé", "Bloqué"}


def main() -> None:
    req_id, status, files, tests = sys.argv[1:5]
    if status not in STATUSES:
        raise SystemExit(f"invalid status {status!r}")
    lines = MATRIX.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        if line.startswith(f"| {req_id} |"):
            cells = line.split(" | ")
            cells[7], cells[8] = status, files
            cells[9] = tests + " |"
            lines[i] = " | ".join(cells)
            break
    else:
        raise SystemExit(f"{req_id} not found")
    MATRIX.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Cards you've removed and don't want suggested again (data/excluded.csv).

The Scryfall search and the draft tool skip these names, so deleting a card
like Old-Growth Dryads (it ramps your opponent, not you) sticks.
"""
from __future__ import annotations

import csv
from pathlib import Path

FIELDS = ["name", "reason"]


def load_excluded(path: str | Path) -> dict[str, str]:
    """{lowercased name: reason}."""
    path = Path(path)
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["name"].strip().lower(): r.get("reason", "") for r in csv.DictReader(f)
                if r.get("name", "").strip()}


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r.get("name", "").strip()]


def _write(path: Path, rows: list[dict[str, str]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["name"].lower()))


def add_excluded(path: str | Path, name: str, reason: str = "") -> None:
    path = Path(path)
    rows = [r for r in _rows(path) if r["name"].strip().lower() != name.lower()]
    rows.append({"name": name, "reason": reason})
    _write(path, rows)


def remove_excluded(path: str | Path, name: str) -> None:
    path = Path(path)
    _write(path, [r for r in _rows(path) if r["name"].strip().lower() != name.lower()])


def list_excluded(path: str | Path) -> list[dict[str, str]]:
    return sorted(_rows(Path(path)), key=lambda r: r["name"].lower())

"""Reading expense lines from JSON or CSV."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from .models import ExpenseLine

_LIST_FIELDS = {"attendee_names"}
_BOOL_FIELDS = {"receipt", "lost_receipt_declaration"}


def _clean_row(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in row.items():
        if key is None:
            continue
        key = key.strip()
        if isinstance(value, str):
            value = value.strip()
            if value == "":
                continue
            if key in _LIST_FIELDS:
                value = [v.strip() for v in value.split(";") if v.strip()]
            elif key in _BOOL_FIELDS:
                value = value.lower() in ("1", "true", "yes", "y", "ja")
        out[key] = value
    return out


def lines_from_csv(text: str) -> list[ExpenseLine]:
    """CSV with a header row named like ExpenseLine's fields. attendee_names uses ';'."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    return [ExpenseLine(**_clean_row(row)) for row in reader]


def lines_from_json(data: Any) -> list[ExpenseLine]:
    """A list of lines, or {"lines": [...]}; generated files ({"line": ...}) also work."""
    if isinstance(data, dict):
        data = data.get("lines", [])
    out = []
    for item in data:
        if isinstance(item, dict) and "line" in item and isinstance(item["line"], dict):
            item = item["line"]
        out.append(ExpenseLine(**item))
    return out


def load_lines(path: str | Path) -> list[ExpenseLine]:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".csv":
        return lines_from_csv(text)
    if p.suffix.lower() == ".jsonl":
        return lines_from_json([json.loads(x) for x in text.splitlines() if x.strip()])
    return lines_from_json(json.loads(text))

"""Loads the written policy (policy.md) and its limits (rules.yaml)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

POLICY_DIR = Path(__file__).parent / "policy"

_HEADING = re.compile(r"^### (\d+\.\d+) (.+)$")


@dataclass(frozen=True)
class Clause:
    id: str
    title: str
    text: str


@dataclass(frozen=True)
class Policy:
    company: str
    version: str
    clauses: dict[str, Clause]
    params: dict[str, dict[str, Any]]

    def p(self, clause: str, key: str) -> Any:
        return self.params[clause][key]

    def clause(self, clause_id: str) -> Clause:
        return self.clauses[clause_id]


def parse_clauses(markdown: str) -> dict[str, Clause]:
    """Split policy.md into clauses keyed by their '### x.y' headings."""
    clauses: dict[str, Clause] = {}
    current: tuple[str, str] | None = None
    body: list[str] = []

    def close() -> None:
        if current:
            text = "\n".join(body).strip()
            clauses[current[0]] = Clause(id=current[0], title=current[1], text=text)

    for line in markdown.splitlines():
        m = _HEADING.match(line)
        if m:
            close()
            current, body = (m.group(1), m.group(2).strip()), []
        elif line.startswith("#"):
            close()
            current, body = None, []
        elif current:
            body.append(line)
    close()
    return clauses


def load_policy(directory: Path | str | None = None) -> Policy:
    d = Path(directory) if directory else POLICY_DIR
    md = (d / "policy.md").read_text(encoding="utf-8")
    cfg = yaml.safe_load((d / "rules.yaml").read_text(encoding="utf-8"))
    clauses = parse_clauses(md)
    params = {str(k): (v or {}) for k, v in cfg["clauses"].items()}
    missing = sorted(set(params) - set(clauses))
    if missing:
        raise ValueError(f"rules.yaml names clauses that policy.md lacks: {missing}")
    return Policy(company=cfg["company"], version=str(cfg["version"]), clauses=clauses, params=params)


@lru_cache(maxsize=1)
def default_policy() -> Policy:
    return load_policy()

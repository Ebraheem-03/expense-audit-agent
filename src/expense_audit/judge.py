"""Judges for the parts of the policy that need reading, not arithmetic.

Two questions need judgement: is the business purpose specific enough to check
(clause 2.3), and does the line describe a prohibited item in words the term
list misses (clause 5.1)?

A judge can only ever return a *flag*. Written rules in rules.py are the only
thing that can reject a line or cut what is paid (policy clause 1).

- HeuristicJudge: offline, deterministic, always available.
- LLMJudge: any OpenAI-compatible chat endpoint. The default is a local Ollama
  server (http://localhost:11434/v1), so nothing leaves the machine. If the
  model is unreachable or answers badly, the line falls back to the heuristic
  and the finding says so.
"""

from __future__ import annotations

import json
import os
import re
from typing import Protocol

import httpx

from .models import ExpenseLine, Finding, Outcome
from .policy import Policy
from .rules import finding

_WORD = re.compile(r"[a-zA-ZäöüÄÖÜß0-9][\w&'./-]*")
_STOP = {"a", "an", "the", "for", "of", "to", "with", "and", "on", "in", "at", "by", "from", "per"}


class Judge(Protocol):
    name: str

    def review(self, line: ExpenseLine, policy: Policy) -> list[Finding]: ...


class HeuristicJudge:
    """Flags purposes that are too short or made only of generic words."""

    name = "heuristic"

    def review(self, line: ExpenseLine, policy: Policy) -> list[Finding]:
        purpose = line.business_purpose.strip()
        if not purpose:
            return []  # missing purpose is a hard rule (rules.check_purpose_present)
        words = [w.lower() for w in _WORD.findall(purpose)]
        content = [w for w in words if w not in _STOP]
        vague = {t.lower() for t in policy.p("2.3", "vague_terms")}
        min_words = policy.p("2.3", "min_words")
        if len(words) < min_words:
            return [
                finding(
                    policy,
                    "2.3",
                    Outcome.flag,
                    f"Purpose '{purpose}' is {len(words)} word(s); too short to check.",
                    source="judge:heuristic",
                )
            ]
        if content and all(w in vague for w in content):
            return [
                finding(
                    policy,
                    "2.3",
                    Outcome.flag,
                    f"Purpose '{purpose}' uses only generic words.",
                    source="judge:heuristic",
                )
            ]
        return []


_SYSTEM = """You review one company expense line against two policy clauses.
Answer with JSON only, no prose, in exactly this shape:
{"purpose_specific": true|false, "purpose_reason": "<one sentence>",
 "prohibited_item": true|false, "prohibited_reason": "<one sentence>"}

Clause 2.3 Business purpose:
{purpose_clause}

Clause 5.1 Personal and prohibited items:
{prohibited_clause}

Judge only from the line. A purpose is specific when a reviewer could check it:
it says what the expense was for and who or what it served. Mark
prohibited_item true only when the merchant or description clearly shows an item
listed in clause 5.1. When unsure, answer false."""


class LLMJudge:
    """Asks a local (or any OpenAI-compatible) model; can only raise flags."""

    name = "llm"

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout: float = 30.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = (base_url or os.getenv("EXPENSE_AUDIT_LLM_URL") or "http://localhost:11434/v1").rstrip("/")
        self.model = model or os.getenv("EXPENSE_AUDIT_LLM_MODEL") or "llama3.2:3b"
        self.api_key = api_key or os.getenv("EXPENSE_AUDIT_LLM_KEY") or "local"
        self.client = client or httpx.Client(timeout=timeout)
        self.fallback = HeuristicJudge()

    def _ask(self, line: ExpenseLine, policy: Policy) -> dict:
        system = _SYSTEM.replace("{purpose_clause}", policy.clause("2.3").text).replace(
            "{prohibited_clause}", policy.clause("5.1").text
        )
        user = json.dumps(
            {
                "category": line.category.value,
                "merchant": line.merchant,
                "description": line.description,
                "business_purpose": line.business_purpose,
                "amount_eur": line.eur,
            },
            ensure_ascii=False,
        )
        r = self.client.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
        )
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", content, re.S)
        data = json.loads(m.group(0) if m else content)
        for key in ("purpose_specific", "prohibited_item"):
            if not isinstance(data.get(key), bool):
                raise ValueError(f"model answer has no boolean '{key}'")
        return data

    def review(self, line: ExpenseLine, policy: Policy) -> list[Finding]:
        purpose_missing = not line.business_purpose.strip()
        try:
            data = self._ask(line, policy)
        except Exception as exc:  # unreachable server, bad JSON, wrong shape
            out = self.fallback.review(line, policy)
            for f in out:
                f.message += f" (model unavailable: {type(exc).__name__}; heuristic used)"
            return out
        out: list[Finding] = []
        if not purpose_missing and not data["purpose_specific"]:
            out.append(
                finding(
                    policy,
                    "2.3",
                    Outcome.flag,
                    f"Model: {data.get('purpose_reason', 'purpose too vague')}",
                    source="judge:llm",
                )
            )
        if data["prohibited_item"]:
            out.append(
                finding(
                    policy,
                    "5.1",
                    Outcome.flag,
                    f"Model: {data.get('prohibited_reason', 'may be a prohibited item')}",
                    source="judge:llm",
                )
            )
        return out


def make_judge(kind: str = "heuristic") -> Judge:
    if kind == "heuristic":
        return HeuristicJudge()
    if kind == "llm":
        return LLMJudge()
    raise ValueError(f"unknown judge '{kind}' (use 'heuristic' or 'llm')")

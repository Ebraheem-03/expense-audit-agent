"""Measures the agent on two labelled sets and writes eval/RESULTS.md.

1. Generated set: seeded synthetic reports with injected violations (synth.py).
   It checks that the code matches the policy at scale. It is not independent:
   the same author wrote the generator and the rules.
2. Hard cases: 58 lines in eval/hard_cases.jsonl, written from policy.md alone,
   aimed at boundaries, wording traps and things a term list cannot see.

Rerun with:  expense-audit eval            (offline, heuristic judge)
             expense-audit eval --judge llm (needs a local model, see README)
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from .engine import audit
from .judge import make_judge
from .models import ExpenseLine, Outcome
from .synth import generate

ROOT = Path(__file__).resolve().parents[2]
HARD_CASES = ROOT / "eval" / "hard_cases.jsonl"

DEFAULTS = {
    "employee_id": "E201",
    "report_id": "HARD",
    "date": "2026-03-04",
    "submitted": "2026-03-09",
    "business_purpose": "Materials for the Corvid Energy workshop on 4 March",
    "receipt": True,
}


def load_hard_cases(path: Path = HARD_CASES) -> list[dict]:
    cases = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        c = json.loads(raw)
        fields = {**DEFAULTS, **c["line"], "id": c["case"]}
        c["line"] = ExpenseLine(**fields)
        cases.append(c)
    return cases


def _score(pairs: list[tuple[dict, object]]) -> dict:
    """pairs: (expected, LineResult)."""
    n = len(pairs)
    dec_ok = sum(1 for e, r in pairs if r.decision.value == e["decision"])
    problems = [(e, r) for e, r in pairs if e["decision"] != "approve"]
    caught = sum(1 for e, r in problems if r.decision.value != "approve")
    clean = [(e, r) for e, r in pairs if e["decision"] == "approve"]
    false_alarms = sum(1 for e, r in clean if r.decision.value != "approve")
    exact = sum(
        1
        for e, r in pairs
        if r.decision.value == e["decision"] and sorted({f.rule for f in r.findings}) == sorted(e["rules"])
    )
    tp: Counter = Counter()
    fp: Counter = Counter()
    fn: Counter = Counter()
    confusion: dict[str, Counter] = defaultdict(Counter)
    for e, r in pairs:
        got, want = {f.rule for f in r.findings}, set(e["rules"])
        for rule in got & want:
            tp[rule] += 1
        for rule in got - want:
            fp[rule] += 1
        for rule in want - got:
            fn[rule] += 1
        confusion[e["decision"]][r.decision.value] += 1
    rules = sorted(set(tp) | set(fp) | set(fn), key=lambda x: [int(p) for p in x.split(".")])
    per_rule = {
        rule: {
            "tp": tp[rule],
            "fp": fp[rule],
            "fn": fn[rule],
            "precision": tp[rule] / (tp[rule] + fp[rule]) if tp[rule] + fp[rule] else None,
            "recall": tp[rule] / (tp[rule] + fn[rule]) if tp[rule] + fn[rule] else None,
        }
        for rule in rules
    }
    return {
        "lines": n,
        "decision_correct": dec_ok,
        "problem_lines": len(problems),
        "problems_caught": caught,
        "clean_lines": len(clean),
        "false_alarms": false_alarms,
        "exact_match": exact,
        "per_rule": per_rule,
        "confusion": {k: dict(v) for k, v in confusion.items()},
    }


def eval_generated(judge_kind: str, reports: int, seed: int) -> dict:
    judge = make_judge(judge_kind)
    data = generate(reports=reports, seed=seed)
    history: list[ExpenseLine] = []
    pairs = []
    for rep in data:
        res = audit([x.line for x in rep], history=history, judge=judge)
        history.extend(x.line for x in rep)
        pairs += [
            ({"decision": x.decision.value, "rules": sorted(x.rules)}, r) for x, r in zip(rep, res.results, strict=True)
        ]
    out = _score(pairs)
    out.update(reports=reports, seed=seed, violating=sum(1 for e, _ in pairs if e["rules"]))
    return out


def eval_hard(judge_kind: str) -> dict:
    judge = make_judge(judge_kind)
    cases = load_hard_cases()
    groups: dict[str, list[dict]] = defaultdict(list)
    for c in cases:
        groups[c.get("group") or c["case"]].append(c)
    pairs, misses = [], []
    payable_checked = payable_ok = 0
    for group in groups.values():
        res = audit([c["line"] for c in group], judge=judge)
        for c, r in zip(group, res.results, strict=True):
            pairs.append((c["expected"], r))
            got_rules = sorted({f.rule for f in r.findings})
            ok = r.decision.value == c["expected"]["decision"] and got_rules == sorted(c["expected"]["rules"])
            if "payable_eur" in c["expected"]:
                payable_checked += 1
                if abs(r.payable_eur - c["expected"]["payable_eur"]) < 0.005:
                    payable_ok += 1
                else:
                    ok = False
            if not ok:
                misses.append(
                    {
                        "case": c["case"],
                        "note": c["note"],
                        "expected": f"{c['expected']['decision']} {c['expected']['rules']}",
                        "got": f"{r.decision.value} {got_rules}",
                    }
                )
    out = _score(pairs)
    out.update(misses=misses, payable_checked=payable_checked, payable_correct=payable_ok)
    return out


def _pct(a: int, b: int) -> str:
    return f"{a}/{b} ({a / b:.1%})" if b else "n/a"


def render_markdown(gen: dict, hard: dict, judge_kind: str) -> str:
    order = [o.value for o in Outcome]
    lines = [
        "# Evaluation results",
        "",
        f"Judge: `{judge_kind}`. Produced by `expense-audit eval"
        + ("" if judge_kind == "heuristic" else f" --judge {judge_kind}")
        + f" --reports {gen['reports']} --seed {gen['seed']}`; rerun it to get the same numbers.",
        "",
        "## Hard cases (written from the policy text)",
        "",
        f"- Decision correct: {_pct(hard['decision_correct'], hard['lines'])}",
        f"- Decision and every cited clause correct: {_pct(hard['exact_match'], hard['lines'])}",
        f"- Lines that break the policy and were not approved: {_pct(hard['problems_caught'], hard['problem_lines'])}",
        f"- Compliant lines wrongly stopped: {_pct(hard['false_alarms'], hard['clean_lines'])}",
        f"- Payable amount correct where the case states one: {_pct(hard['payable_correct'], hard['payable_checked'])}",
        "",
    ]
    if hard["misses"]:
        lines += ["Misses:", "", "| Case | What it tests | Expected | Got |", "| --- | --- | --- | --- |"]
        lines += [f"| {m['case']} | {m['note']} | {m['expected']} | {m['got']} |" for m in hard["misses"]]
        lines.append("")
    lines += [
        "## Generated set (synthetic, seeded)",
        "",
        f"{gen['reports']} reports, {gen['lines']} lines, {gen['violating']} with an injected violation.",
        "This set checks the code against the policy at scale. It is not an independent test:",
        "the generator and the rules were written by the same person.",
        "",
        f"- Decision correct: {_pct(gen['decision_correct'], gen['lines'])}",
        f"- Decision and every cited clause correct: {_pct(gen['exact_match'], gen['lines'])}",
        "",
        "Decisions (rows expected, columns given):",
        "",
        "| | " + " | ".join(order) + " |",
        "| --- |" + " --- |" * len(order),
    ]
    for exp in order:
        row = gen["confusion"].get(exp, {})
        lines.append(f"| {exp} | " + " | ".join(str(row.get(o, 0)) for o in order) + " |")
    lines += [
        "",
        "Per clause:",
        "",
        "| Clause | Found | Missed | Wrongly raised | Precision | Recall |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for rule, m in gen["per_rule"].items():
        p = "n/a" if m["precision"] is None else f"{m['precision']:.3f}"
        r = "n/a" if m["recall"] is None else f"{m['recall']:.3f}"
        lines.append(f"| {rule} | {m['tp']} | {m['fn']} | {m['fp']} | {p} | {r} |")
    lines.append("")
    return "\n".join(lines)


def run(judge_kind: str = "heuristic", reports: int = 300, seed: int = 20261220, write: bool = True) -> dict:
    gen = eval_generated(judge_kind, reports, seed)
    hard = eval_hard(judge_kind)
    result = {"judge": judge_kind, "generated": gen, "hard_cases": hard}
    if write:
        suffix = "" if judge_kind == "heuristic" else f"_{judge_kind}"
        (ROOT / "eval" / f"RESULTS{suffix}.md").write_text(render_markdown(gen, hard, judge_kind), encoding="utf-8")
        (ROOT / "eval" / f"results{suffix}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result

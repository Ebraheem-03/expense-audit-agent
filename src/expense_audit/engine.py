"""Runs every check over a report and turns findings into decisions."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from .judge import HeuristicJudge, Judge
from .models import AuditResult, ExpenseLine, Finding, LineResult, Outcome, ReportSummary
from .policy import Policy, default_policy
from .rules import LINE_CHECKS, check_duplicates, check_splits


def _decide(line: ExpenseLine, findings: list[Finding]) -> LineResult:
    claimed = line.eur
    decision = max((f.outcome for f in findings), key=lambda o: o.rank, default=Outcome.approve)
    caps = [f.payable_eur for f in findings if f.payable_eur is not None]
    payable = min([claimed, *caps]) if caps else claimed
    if decision == Outcome.reject:
        payable = 0.0
    findings = sorted(findings, key=lambda f: (-f.outcome.rank, [int(p) for p in f.rule.split(".")]))
    return LineResult(
        line_id=line.id,
        decision=decision,
        claimed_eur=round(claimed, 2),
        payable_eur=round(max(payable, 0.0), 2),
        findings=findings,
    )


def audit(
    lines: list[ExpenseLine],
    *,
    history: Iterable[ExpenseLine] = (),
    judge: Judge | None = None,
    policy: Policy | None = None,
) -> AuditResult:
    policy = policy or default_policy()
    judge = judge or HeuristicJudge()

    ids = [line.id for line in lines]
    if len(set(ids)) != len(ids):
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        raise ValueError(f"line ids must be unique within a report: {dupes}")

    per_line: dict[str, list[Finding]] = {line.id: [] for line in lines}
    for line in lines:
        for check in LINE_CHECKS:
            per_line[line.id].extend(check(line, policy))
        for f in judge.review(line, policy):
            # Policy clause 1: a judge may only flag. Enforced here, not trusted.
            if f.outcome != Outcome.flag:
                f.outcome = Outcome.flag
            f.payable_eur = None
            per_line[line.id].append(f)
    dupes = check_duplicates(lines, history, policy)
    for cross in (dupes, check_splits(lines, policy, exclude=set(dupes))):
        for line_id, fs in cross.items():
            per_line[line_id].extend(fs)

    results = [_decide(line, per_line[line.id]) for line in lines]
    counts = Counter(r.decision.value for r in results)
    summary = ReportSummary(
        lines=len(results),
        claimed_eur=round(sum(r.claimed_eur for r in results), 2),
        payable_eur=round(sum(r.payable_eur for r in results if r.decision in (Outcome.approve, Outcome.adjust)), 2),
        cut_eur=round(sum(r.claimed_eur - r.payable_eur for r in results if r.decision == Outcome.adjust), 2),
        held_eur=round(sum(r.claimed_eur for r in results if r.decision == Outcome.flag), 2),
        rejected_eur=round(sum(r.claimed_eur for r in results if r.decision == Outcome.reject), 2),
        counts={o.value: counts.get(o.value, 0) for o in Outcome},
    )
    return AuditResult(policy_version=policy.version, judge=judge.name, summary=summary, results=results)

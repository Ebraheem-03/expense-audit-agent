"""Command line: audit, generate, eval, serve."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .engine import audit
from .io import load_lines
from .judge import make_judge

MARK = {"approve": "APPROVED", "adjust": "ADJUSTED", "flag": "FLAGGED", "reject": "REJECTED"}


def _cmd_audit(a: argparse.Namespace) -> int:
    lines = load_lines(a.file)
    history = load_lines(a.history) if a.history else []
    result = audit(lines, history=history, judge=make_judge(a.judge))
    if a.format == "json":
        print(result.model_dump_json(indent=2))
        return 0
    for r in result.results:
        print(
            f"{r.line_id:<8} {MARK[r.decision.value]:<9} claimed {r.claimed_eur:>10,.2f}  payable {r.payable_eur:>10,.2f}"
        )
        for f in r.findings:
            print(f"           {f.rule:<4} {f.title}: {f.message}" + ("" if f.source == "rule" else f" [{f.source}]"))
    s = result.summary
    print()
    print(
        f"{s.lines} lines | claimed EUR {s.claimed_eur:,.2f} | payable EUR {s.payable_eur:,.2f} | "
        f"cut EUR {s.cut_eur:,.2f} | held EUR {s.held_eur:,.2f} | rejected EUR {s.rejected_eur:,.2f}"
    )
    return 0


def _cmd_generate(a: argparse.Namespace) -> int:
    from .synth import generate

    data = generate(reports=a.reports, seed=a.seed, rate=a.rate)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for rep in data:
            for item in rep:
                f.write(json.dumps(item.to_json(), ensure_ascii=False) + "\n")
    n = sum(len(r) for r in data)
    print(f"wrote {n} labelled lines in {len(data)} reports to {out}")
    return 0


def _cmd_eval(a: argparse.Namespace) -> int:
    from .evaluate import run

    r = run(judge_kind=a.judge, reports=a.reports, seed=a.seed, write=not a.no_write)
    h, g = r["hard_cases"], r["generated"]
    print(
        f"hard cases: {h['decision_correct']}/{h['lines']} decisions right, "
        f"{h['problems_caught']}/{h['problem_lines']} problem lines stopped, "
        f"{h['false_alarms']}/{h['clean_lines']} clean lines wrongly stopped"
    )
    for m in h["misses"]:
        print(f"  miss {m['case']}: expected {m['expected']}, got {m['got']} ({m['note']})")
    print(f"generated: {g['decision_correct']}/{g['lines']} decisions right ({g['violating']} violations)")
    return 0


def _cmd_serve(a: argparse.Namespace) -> int:
    import uvicorn

    print(f"Expense audit agent on http://{a.host}:{a.port}")
    uvicorn.run("expense_audit.api:app", host=a.host, port=a.port, reload=a.reload)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="expense-audit", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("audit", help="audit a report (.json, .jsonl or .csv)")
    s.add_argument("file")
    s.add_argument("--history", help="earlier claims, for duplicate checks")
    s.add_argument("--judge", choices=["heuristic", "llm"], default="heuristic")
    s.add_argument("--format", choices=["table", "json"], default="table")
    s.set_defaults(func=_cmd_audit)

    s = sub.add_parser("generate", help="write a labelled synthetic dataset")
    s.add_argument("--reports", type=int, default=50)
    s.add_argument("--seed", type=int, default=20261220)
    s.add_argument("--rate", type=float, default=0.25, help="share of lines given a violation")
    s.add_argument("--out", default="data/generated.jsonl")
    s.set_defaults(func=_cmd_generate)

    s = sub.add_parser("eval", help="measure against the labelled sets, write eval/RESULTS.md")
    s.add_argument("--judge", choices=["heuristic", "llm"], default="heuristic")
    s.add_argument("--reports", type=int, default=300)
    s.add_argument("--seed", type=int, default=20261220)
    s.add_argument("--no-write", action="store_true")
    s.set_defaults(func=_cmd_eval)

    s = sub.add_parser("serve", help="run the API and demo page on localhost")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--reload", action="store_true")
    s.set_defaults(func=_cmd_serve)

    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())

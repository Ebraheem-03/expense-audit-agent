from __future__ import annotations

import json
from pathlib import Path

from expense_audit.engine import audit
from expense_audit.evaluate import ROOT, eval_generated, load_hard_cases, run
from expense_audit.io import lines_from_csv, load_lines
from expense_audit.synth import generate

PKG = ROOT / "src" / "expense_audit"


def test_generator_is_deterministic():
    a = [[x.to_json() for x in rep] for rep in generate(20, seed=7)]
    b = [[x.to_json() for x in rep] for rep in generate(20, seed=7)]
    c = [[x.to_json() for x in rep] for rep in generate(20, seed=8)]
    assert a == b and a != c


def test_generated_labels_cover_every_clause():
    rules = {r for rep in generate(300) for x in rep for r in x.rules}
    expected = {
        "2.1",
        "2.2",
        "2.3",
        "2.4",
        "2.5",
        "3.1",
        "3.2",
        "3.3",
        "4.1",
        "4.2",
        "4.3",
        "4.4",
        "5.1",
        "6.1",
        "6.2",
        "6.3",
    }
    assert rules == expected


def test_engine_agrees_with_generator_labels():
    g = eval_generated("heuristic", reports=80, seed=99)
    assert g["exact_match"] == g["lines"]


def test_hard_cases_load_and_have_unique_ids():
    cases = load_hard_cases()
    assert len(cases) == 58
    assert len({c["case"] for c in cases}) == 58


def test_committed_results_are_what_the_script_produces():
    """Every number in eval/RESULTS.md must come from rerunning the script."""
    committed = json.loads((ROOT / "eval" / "results.json").read_text())
    fresh = run(
        "heuristic", reports=committed["generated"]["reports"], seed=committed["generated"]["seed"], write=False
    )
    assert json.loads(json.dumps(fresh)) == committed


def test_csv_and_json_sample_give_the_same_audit():
    a = audit(load_lines(PKG / "data" / "sample_report.json"))
    b = audit(load_lines(ROOT / "examples" / "sample_report.csv"))
    assert a.model_dump() == b.model_dump()


def test_sample_report_shows_all_four_outcomes():
    s = audit(load_lines(PKG / "data" / "sample_report.json")).summary
    assert all(v > 0 for v in s.counts.values())


def test_csv_reader_handles_bom_bools_lists_and_blanks():
    text = (
        "\ufeffid,employee_id,date,submitted,category,merchant,amount,receipt,attendee_names,business_purpose,fx_rate\n"
        "X1,E1,2026-03-04,2026-03-05,client_meal,Bistro,100,no,A; B (Client) ;,Dinner with Corvid Energy after review,\n"
    )
    (line,) = lines_from_csv(text)
    assert line.receipt is False
    assert line.attendee_names == ["A", "B (Client)"]
    assert line.fx_rate is None


def test_generated_jsonl_can_be_audited_back(tmp_path: Path):
    from expense_audit.cli import main

    out = tmp_path / "g.jsonl"
    assert main(["generate", "--reports", "3", "--out", str(out)]) == 0
    assert len(load_lines(out)) == sum(1 for _ in out.open())

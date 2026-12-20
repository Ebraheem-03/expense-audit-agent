from __future__ import annotations

import re

import pytest

from expense_audit.policy import POLICY_DIR, load_policy, parse_clauses
from expense_audit.rules import LINE_CHECKS


def test_every_policy_clause_has_limits_and_every_limit_has_a_clause(policy):
    md_ids = set(parse_clauses((POLICY_DIR / "policy.md").read_text()))
    assert md_ids == set(policy.params), "policy.md and rules.yaml must name the same clauses"


def test_every_clause_is_checked_somewhere(policy):
    import inspect

    import expense_audit.judge as judge
    import expense_audit.rules as rules

    source = inspect.getsource(rules) + inspect.getsource(judge)
    for cid in policy.clauses:
        assert re.search(rf'"{re.escape(cid)}"', source), f"no check cites clause {cid}"


def test_clause_text_is_the_written_paragraph(policy):
    c = policy.clause("2.1")
    assert c.title == "Receipts"
    assert "EUR 25.00 or more" in c.text
    assert "###" not in c.text


def test_tables_stay_inside_their_clause(policy):
    assert "| Dinner | EUR 50.00 |" in policy.clause("3.1").text
    assert "Tier A" in policy.clause("4.1").text


def test_rules_yaml_naming_a_missing_clause_is_refused(tmp_path):
    (tmp_path / "policy.md").write_text("# P\n\n### 2.1 Receipts\n\nText.\n")
    (tmp_path / "rules.yaml").write_text('company: X\nversion: "1"\nclauses:\n  "2.1": {}\n  "9.9": {}\n')
    with pytest.raises(ValueError, match="9.9"):
        load_policy(tmp_path)


def test_line_checks_are_all_registered():
    names = {f.__name__ for f in LINE_CHECKS}
    assert {"check_receipt", "check_prohibited", "check_weekend", "check_hotel"} <= names

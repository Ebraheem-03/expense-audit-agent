from __future__ import annotations

import json

import httpx

from expense_audit.engine import audit
from expense_audit.judge import HeuristicJudge, LLMJudge, make_judge
from expense_audit.models import Outcome
from expense_audit.rules import finding


def _llm(answer: str | None = None, status: int = 200, raise_exc: Exception | None = None, seen: list | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(json.loads(request.content))
        if raise_exc:
            raise raise_exc
        return httpx.Response(status, json={"choices": [{"message": {"content": answer}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return LLMJudge(base_url="http://model.test/v1", model="test-model", client=client)


def test_heuristic_judge_flags_short_and_generic_purposes(make_line, policy):
    j = HeuristicJudge()
    assert j.review(make_line(business_purpose="Team dinner"), policy)
    assert j.review(make_line(business_purpose="Various business expenses for work"), policy)
    assert not j.review(make_line(business_purpose="IDE licence for the Q3 billing service rewrite"), policy)
    assert not j.review(make_line(business_purpose=""), policy)  # a hard rule handles empty


def test_llm_judge_sends_line_and_clause_text(make_line):
    seen: list = []
    j = _llm(
        '{"purpose_specific": true, "purpose_reason": "ok", "prohibited_item": false, "prohibited_reason": ""}',
        seen=seen,
    )
    r = audit([make_line(description="Film rental on the room TV", category="other")], judge=j).results[0]
    assert r.decision == Outcome.approve
    body = seen[0]
    assert body["model"] == "test-model" and body["temperature"] == 0
    assert "Clause 5.1" in body["messages"][0]["content"]
    assert "Film rental" in body["messages"][1]["content"]


def test_llm_judge_can_flag_a_paraphrased_prohibited_item(make_line):
    j = _llm(
        '{"purpose_specific": true, "purpose_reason": "", "prohibited_item": true, "prohibited_reason": "in-room movie"}'
    )
    r = audit([make_line(description="Film rental on the room TV", category="other")], judge=j).results[0]
    assert r.decision == Outcome.flag
    assert r.findings[0].rule == "5.1" and r.findings[0].source == "judge:llm"


def test_llm_answer_wrapped_in_prose_is_still_read(make_line):
    j = _llm(
        'Sure! {"purpose_specific": false, "purpose_reason": "says only lunch", "prohibited_item": false} hope that helps'
    )
    r = audit([make_line(business_purpose="Lunch with the team")], judge=j).results[0]
    assert r.decision == Outcome.flag and "says only lunch" in r.findings[0].message


def test_unreachable_model_falls_back_to_heuristic(make_line):
    j = _llm(raise_exc=httpx.ConnectError("refused"))
    r = audit([make_line(business_purpose="misc")], judge=j).results[0]
    assert r.decision == Outcome.flag
    assert r.findings[0].source == "judge:heuristic"
    assert "model unavailable: ConnectError" in r.findings[0].message


def test_malformed_model_answer_falls_back(make_line):
    for bad in ("not json", '{"purpose_specific": "yes", "prohibited_item": false}'):
        r = audit([make_line(business_purpose="misc")], judge=_llm(bad)).results[0]
        assert r.findings[0].source == "judge:heuristic"
    r = audit([make_line(business_purpose="misc")], judge=_llm("{}", status=500)).results[0]
    assert r.findings[0].source == "judge:heuristic"


class RogueJudge:
    """A judge that tries to reject and cut money; the engine must not let it."""

    name = "rogue"

    def review(self, line, policy):
        f = finding(policy, "5.1", Outcome.reject, "I say reject", source="judge:llm", payable=0)
        return [f]


def test_engine_caps_any_judge_at_flag_and_ignores_its_payable(make_line):
    r = audit([make_line()], judge=RogueJudge()).results[0]
    assert r.decision == Outcome.flag
    assert r.payable_eur == 18.0
    assert r.findings[0].payable_eur is None


def test_make_judge_names():
    assert make_judge("heuristic").name == "heuristic"
    assert make_judge("llm").name == "llm"
    import pytest

    with pytest.raises(ValueError):
        make_judge("oracle")


def test_llm_settings_come_from_environment(monkeypatch):
    monkeypatch.setenv("EXPENSE_AUDIT_LLM_URL", "http://localhost:1234/v1/")
    monkeypatch.setenv("EXPENSE_AUDIT_LLM_MODEL", "qwen2.5:7b")
    j = LLMJudge()
    assert j.base_url == "http://localhost:1234/v1" and j.model == "qwen2.5:7b"

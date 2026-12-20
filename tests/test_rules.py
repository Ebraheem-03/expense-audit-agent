from __future__ import annotations

import pytest

from expense_audit.engine import audit
from expense_audit.models import Outcome


def one(line, **kw):
    return audit([line], **kw).results[0]


def rules_of(result):
    return sorted({f.rule for f in result.findings})


def test_clean_line_is_approved_in_full(make_line):
    r = one(make_line())
    assert r.decision == Outcome.approve
    assert r.payable_eur == r.claimed_eur == 18.0
    assert r.findings == []


@pytest.mark.parametrize(
    ("amount", "receipt", "declared", "decision"),
    [
        (24.99, False, False, "approve"),
        (25.00, False, False, "reject"),
        (40, False, True, "flag"),
        (40, True, False, "approve"),
    ],
)
def test_receipts(make_line, amount, receipt, declared, decision):
    r = one(make_line(amount=amount, receipt=receipt, lost_receipt_declaration=declared))
    assert r.decision.value == decision


@pytest.mark.parametrize(("submitted", "decision"), [("2026-05-03", "approve"), ("2026-05-04", "reject")])
def test_deadline_counts_60_days(make_line, submitted, decision):
    # 2026-03-04 + 60 days = 2026-05-03
    assert one(make_line(submitted=submitted)).decision.value == decision


def test_missing_purpose_rejects_and_vague_purpose_flags(make_line):
    assert one(make_line(business_purpose="")).decision == Outcome.reject
    r = one(make_line(business_purpose="misc"))
    assert r.decision == Outcome.flag and r.findings[0].source == "judge:heuristic"


def test_fx_rate_missing_and_deviation(make_line):
    assert rules_of(one(make_line(currency="usd", amount=50))) == ["2.4"]
    ok = one(make_line(category="software", currency="USD", amount=100, fx_rate=0.92, amount_eur=93.84))
    assert ok.decision == Outcome.approve
    off = one(make_line(category="software", currency="USD", amount=100, fx_rate=0.92, amount_eur=94.0))
    assert rules_of(off) == ["2.4"]


def test_euro_amount_derived_from_rate_when_not_claimed(make_line):
    line = make_line(currency="GBP", amount=10, fx_rate=1.17)
    assert line.eur == 11.7


def test_meal_cut_to_the_per_person_limit(make_line):
    r = one(make_line(category="meal", meal_type="dinner", amount=130, attendees=2))
    assert r.decision == Outcome.adjust and r.payable_eur == 100.0


def test_alcohol_removed_then_meal_limit_applies_to_food_only(make_line):
    r = one(make_line(category="meal", meal_type="lunch", amount=40, alcohol_eur=8))
    # food 32 > 25 -> 25; alcohol rule alone would allow 32; the lower cap wins
    assert rules_of(r) == ["3.1", "3.3"]
    assert r.payable_eur == 25.0


def test_client_meal_names_cap_and_alcohol_share(make_line):
    names = ["A", "B (Client)"]
    assert (
        one(make_line(category="client_meal", amount=170, attendees=2, attendee_names=names)).decision
        == Outcome.approve
    )
    r = one(make_line(category="client_meal", amount=200, attendees=2, attendee_names=names))
    assert r.decision == Outcome.adjust and r.payable_eur == 180
    assert rules_of(one(make_line(category="client_meal", amount=100, attendees=2))) == ["3.2"]
    assert rules_of(
        one(make_line(category="client_meal", amount=100, attendees=2, attendee_names=names, alcohol_eur=31))
    ) == ["3.3"]


@pytest.mark.parametrize(
    ("city", "per_night", "decision", "payable"),
    [
        ("Munich", 180, "approve", 360),
        ("zürich", 181, "adjust", 360),
        ("Leipzig", 131, "adjust", 260),
        ("", 120, "approve", 240),
    ],
)
def test_hotel_tiers(make_line, city, per_night, decision, payable):
    r = one(make_line(category="hotel", city=city, nights=2, amount=per_night * 2, trip_id="T"))
    assert r.decision.value == decision and r.payable_eur == payable


@pytest.mark.parametrize(
    ("cls", "hours", "pre", "decision"),
    [
        ("economy", 1, "", "approve"),
        ("premium_economy", 6, "", "approve"),
        ("premium_economy", 5.9, "", "reject"),
        ("business", 11, "", "reject"),
        ("business", 11, "PA-1", "flag"),
        ("first", 11, "", "reject"),
    ],
)
def test_flight_classes(make_line, cls, hours, pre, decision):
    r = one(
        make_line(
            category="flight", amount=400, travel_class=cls, duration_hours=hours, preapproval_id=pre, trip_id="T"
        )
    )
    assert r.decision.value == decision


@pytest.mark.parametrize(("hours", "decision"), [(4, "flag"), (4.1, "approve")])
def test_first_class_train_needs_more_than_4_hours(make_line, hours, decision):
    r = one(make_line(category="train", amount=90, travel_class="first", duration_hours=hours, trip_id="T"))
    assert r.decision.value == decision


def test_taxi_review_line(make_line):
    assert one(make_line(category="taxi", amount=80, trip_id="T")).decision == Outcome.approve
    assert one(make_line(category="taxi", amount=80.01, trip_id="T")).decision == Outcome.flag


@pytest.mark.parametrize(
    ("merchant", "description", "category", "decision"),
    [
        ("Spar Supermarkt", "Snacks for the workshop room", "other", "approve"),
        ("Fine Dining am See", "Dinner", "other", "approve"),
        ("Kurhaus Spa Hotel", "Room, 1 night", "hotel", "approve"),
        ("Kurhaus Spa Hotel", "Room and spa treatment", "hotel", "reject"),
        ("Hotel Arkade", "Minibar", "other", "reject"),
        ("Hotel Arkade", "mini bar, two drinks", "other", "reject"),
        ("Fitness First", "Day pass", "other", "reject"),
        ("Stadt Köln", "Bußgeld Falschparken", "other", "reject"),
        ("Museum Shop", "Souvenirs", "other", "reject"),
        ("Spa-Garden Café", "Lunch", "other", "approve"),
    ],
)
def test_prohibited_terms_match_whole_words(make_line, merchant, description, category, decision):
    kw = {"city": "Baden-Baden", "nights": 1, "trip_id": "T"} if category == "hotel" else {}
    r = one(make_line(merchant=merchant, description=description, category=category, amount=20, **kw))
    assert r.decision.value == decision


def test_weekend_needs_a_trip(make_line):
    assert rules_of(one(make_line(date="2026-03-07"))) == ["6.3"]
    assert one(make_line(date="2026-03-07", trip_id="T1")).decision == Outcome.approve


def test_duplicates_inside_report_and_against_history(make_line):
    a = make_line(category="taxi", merchant="Café Mira", amount=30, trip_id="T")
    b = make_line(category="taxi", merchant="CAFE MIRA", amount=30, trip_id="T")
    res = audit([a, b]).results
    assert res[0].decision == Outcome.approve
    assert res[1].decision == Outcome.reject and "T" in res[1].findings[0].message
    again = make_line(category="taxi", merchant="Cafe-Mira", amount=30, trip_id="T")
    assert one(again, history=[a]).decision == Outcome.reject


def test_split_purchase_flags_every_part(make_line):
    parts = [make_line(merchant="Elektro Pfister", amount=x, receipt=False) for x in (12, 10, 9)]
    res = audit(parts).results
    assert all(r.decision == Outcome.flag and rules_of(r) == ["6.2"] for r in res)


def test_small_buys_under_the_limit_together_are_not_a_split(make_line):
    res = audit([make_line(amount=10, receipt=False), make_line(amount=12, receipt=False)]).results
    assert all(r.decision == Outcome.approve for r in res)


def test_duplicate_copy_does_not_also_count_as_a_split(make_line):
    a = make_line(category="meal", meal_type="lunch", merchant="Café Mira", amount=22.4)
    b = make_line(category="meal", meal_type="lunch", merchant="Cafe Mira", amount=22.4)
    res = audit([a, b]).results
    assert rules_of(res[0]) == [] and rules_of(res[1]) == ["6.1"]


def test_strictest_outcome_wins_and_reject_pays_nothing(make_line):
    r = one(make_line(category="meal", meal_type="dinner", amount=70, receipt=False))
    assert r.decision == Outcome.reject and r.payable_eur == 0
    assert [f.outcome.value for f in r.findings] == ["reject", "adjust"]


def test_ids_must_be_unique(make_line):
    with pytest.raises(ValueError, match="unique"):
        audit([make_line(id="X"), make_line(id="X")])


def test_summary_adds_up(make_line):
    lines = [
        make_line(),  # approve 18
        make_line(category="meal", meal_type="dinner", amount=60),  # adjust 60 -> 50
        make_line(category="taxi", amount=90, trip_id="T"),  # flag 90
        make_line(merchant="Hotel Arkade", description="Minibar", category="other", amount=12),  # reject 12
    ]
    s = audit(lines).summary
    assert (s.claimed_eur, s.payable_eur, s.cut_eur, s.held_eur, s.rejected_eur) == (180, 68, 10, 90, 12)
    assert s.payable_eur + s.cut_eur + s.held_eur + s.rejected_eur == s.claimed_eur
    assert s.counts == {"approve": 1, "adjust": 1, "flag": 1, "reject": 1}

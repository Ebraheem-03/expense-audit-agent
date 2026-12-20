"""Deterministic checks, one function per policy clause.

Line checks look at one line. Cross-line checks (6.1, 6.2) look at the whole
report plus any earlier claims. Every check returns a list of Findings; an empty
list means the clause is satisfied.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Iterable

from .models import Category, ExpenseLine, Finding, Outcome
from .policy import Policy


def _eur(x: float) -> str:
    return f"EUR {x:,.2f}"


def finding(
    policy: Policy,
    clause_id: str,
    outcome: Outcome,
    message: str,
    *,
    payable: float | None = None,
    source: str = "rule",
) -> Finding:
    c = policy.clause(clause_id)
    return Finding(
        rule=clause_id,
        title=c.title,
        outcome=outcome,
        message=message,
        clause_text=c.text,
        source=source,
        payable_eur=None if payable is None else round(payable, 2),
    )


# ---------------------------------------------------------------- 2. every claim


def check_receipt(line: ExpenseLine, policy: Policy) -> list[Finding]:
    limit = policy.p("2.1", "receipt_threshold_eur")
    if line.receipt or line.eur < limit:
        return []
    if line.lost_receipt_declaration:
        return [
            finding(
                policy, "2.1", Outcome.flag, f"No receipt for {_eur(line.eur)}; a lost-receipt declaration was signed."
            )
        ]
    return [
        finding(policy, "2.1", Outcome.reject, f"No receipt for {_eur(line.eur)} (receipts needed from {_eur(limit)}).")
    ]


def check_deadline(line: ExpenseLine, policy: Policy) -> list[Finding]:
    days = (line.submitted - line.date).days
    limit = policy.p("2.2", "max_days_to_submit")
    if days > limit:
        return [finding(policy, "2.2", Outcome.reject, f"Submitted {days} days after the transaction (limit {limit}).")]
    return []


def check_purpose_present(line: ExpenseLine, policy: Policy) -> list[Finding]:
    if not line.business_purpose.strip():
        return [finding(policy, "2.3", Outcome.reject, "No business purpose given.")]
    return []


def check_currency(line: ExpenseLine, policy: Policy) -> list[Finding]:
    if line.currency == "EUR":
        return []
    if not line.fx_rate:
        return [finding(policy, "2.4", Outcome.flag, f"Paid in {line.currency} but no exchange rate was given.")]
    expected = line.amount * line.fx_rate
    if line.amount_eur is None:
        return []
    deviation = abs(line.amount_eur - expected) / expected
    limit = policy.p("2.4", "max_fx_deviation")
    if deviation > limit + 1e-9:
        return [
            finding(
                policy,
                "2.4",
                Outcome.flag,
                f"Claimed {_eur(line.amount_eur)}, but {line.amount:,.2f} {line.currency} "
                f"x {line.fx_rate} = {_eur(expected)} ({deviation:.1%} apart, limit {limit:.0%}).",
            )
        ]
    return []


def check_preapproval(line: ExpenseLine, policy: Policy) -> list[Finding]:
    limit = policy.p("2.5", "preapproval_above_eur")
    if line.eur > limit and not line.preapproval_id.strip():
        return [
            finding(
                policy,
                "2.5",
                Outcome.flag,
                f"{_eur(line.eur)} is above {_eur(limit)} and has no pre-approval reference.",
            )
        ]
    return []


# ---------------------------------------------------------------------- 3. meals


def check_meal_limit(line: ExpenseLine, policy: Policy) -> list[Finding]:
    if line.category != Category.meal or not line.meal_type:
        return []
    per_person = policy.p("3.1", "meal_limits_eur")[line.meal_type]
    allowed = per_person * line.attendees
    food = line.eur - line.alcohol_eur  # alcohol is handled by 3.3
    if food > allowed + 0.005:
        return [
            finding(
                policy,
                "3.1",
                Outcome.adjust,
                f"{line.meal_type.title()} for {line.attendees}: {_eur(food)} is above the "
                f"{_eur(per_person)} per-person limit ({_eur(allowed)} in total).",
                payable=allowed,
            )
        ]
    return []


def check_client_meal(line: ExpenseLine, policy: Policy) -> list[Finding]:
    if line.category != Category.client_meal:
        return []
    out: list[Finding] = []
    named = [n for n in line.attendee_names if n.strip()]
    if not named:
        out.append(finding(policy, "3.2", Outcome.flag, "Client entertainment without attendee names."))
    per = policy.p("3.2", "per_attendee_eur")
    allowed = per * line.attendees
    if line.eur > allowed + 0.005:
        out.append(
            finding(
                policy,
                "3.2",
                Outcome.adjust,
                f"{_eur(line.eur)} for {line.attendees} attendees is above "
                f"{_eur(per)} each ({_eur(allowed)} in total).",
                payable=allowed,
            )
        )
    return out


def check_alcohol(line: ExpenseLine, policy: Policy) -> list[Finding]:
    if line.alcohol_eur <= 0:
        return []
    if line.category == Category.client_meal:
        share = line.alcohol_eur / line.eur
        limit = policy.p("3.3", "max_alcohol_share")
        if share > limit + 1e-9:
            return [
                finding(
                    policy,
                    "3.3",
                    Outcome.flag,
                    f"Alcohol is {_eur(line.alcohol_eur)}, {share:.0%} of the bill (limit {limit:.0%}).",
                )
            ]
        return []
    return [
        finding(
            policy,
            "3.3",
            Outcome.adjust,
            f"{_eur(line.alcohol_eur)} of alcohol on a non-client expense is removed.",
            payable=line.eur - line.alcohol_eur,
        )
    ]


# --------------------------------------------------------------------- 4. travel


def check_hotel(line: ExpenseLine, policy: Policy) -> list[Finding]:
    if line.category != Category.hotel:
        return []
    nights = line.nights or 1
    tier_a = {c.lower() for c in policy.p("4.1", "tier_a_cities")}
    is_a = line.city.strip().lower() in tier_a
    cap = policy.p("4.1", "tier_a_nightly_eur" if is_a else "tier_b_nightly_eur")
    per_night = line.eur / nights
    if per_night > cap + 0.005:
        tier = "Tier A" if is_a else "Tier B"
        return [
            finding(
                policy,
                "4.1",
                Outcome.adjust,
                f"{_eur(per_night)} a night in {line.city or 'an unnamed city'} ({tier}) is above "
                f"{_eur(cap)}; {nights} night(s) allow {_eur(cap * nights)}.",
                payable=cap * nights,
            )
        ]
    return []


def check_flight(line: ExpenseLine, policy: Policy) -> list[Finding]:
    if line.category != Category.flight or not line.travel_class:
        return []
    cls, hours = line.travel_class, line.duration_hours or 0
    if cls == "economy":
        return []
    if cls == "premium_economy":
        need = policy.p("4.2", "premium_economy_min_hours")
        if hours >= need:
            return []
        return [
            finding(policy, "4.2", Outcome.reject, f"Premium economy on a {hours:g} h flight (allowed from {need} h).")
        ]
    label = cls.replace("_", " ")
    if line.preapproval_id.strip():
        return [
            finding(
                policy,
                "4.2",
                Outcome.flag,
                f"{label.title()} class with pre-approval {line.preapproval_id}; needs review.",
            )
        ]
    return [finding(policy, "4.2", Outcome.reject, f"{label.title()} class without pre-approval.")]


def check_train(line: ExpenseLine, policy: Policy) -> list[Finding]:
    if line.category != Category.train or line.travel_class != "first":
        return []
    need = policy.p("4.3", "first_class_min_hours")
    hours = line.duration_hours or 0
    if hours > need:
        return []
    return [finding(policy, "4.3", Outcome.flag, f"First class on a {hours:g} h journey (allowed above {need} h).")]


def check_taxi(line: ExpenseLine, policy: Policy) -> list[Finding]:
    limit = policy.p("4.4", "taxi_review_above_eur")
    if line.category == Category.taxi and line.eur > limit:
        return [finding(policy, "4.4", Outcome.flag, f"Taxi of {_eur(line.eur)} (review above {_eur(limit)}).")]
    return []


# ----------------------------------------------------------------- 5. prohibited


def _term_pattern(term: str) -> re.Pattern[str]:
    return re.compile(r"(?<![\w-])" + re.escape(term.lower()) + r"(?![\w-])")


def check_prohibited(line: ExpenseLine, policy: Policy) -> list[Finding]:
    terms: dict[str, str] = policy.p("5.1", "prohibited_terms")
    # A hotel's own name can contain "Spa" or "Fitness"; for hotel lines only the
    # description (what was bought) is checked, not the merchant name.
    fields = [line.description] if line.category == Category.hotel else [line.merchant, line.description]
    text = " ".join(fields).lower()
    for term, label in terms.items():
        if _term_pattern(term).search(text):
            return [finding(policy, "5.1", Outcome.reject, f"Looks like a {label} (matched '{term}').")]
    return []


# --------------------------------------------------------------- 6. cross-line


def _norm_merchant(m: str) -> str:
    """'Café Mira', 'CAFE MIRA' and 'Cafe-Mira' all count as the same merchant."""
    m = m.replace("ß", "ss")
    m = unicodedata.normalize("NFKD", m).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", m.lower())


def check_weekend(line: ExpenseLine, policy: Policy) -> list[Finding]:
    if line.date.weekday() >= 5 and not line.trip_id.strip():
        day = line.date.strftime("%A")
        return [finding(policy, "6.3", Outcome.flag, f"Dated on a {day} and not linked to a trip.")]
    return []


def check_duplicates(
    lines: list[ExpenseLine], history: Iterable[ExpenseLine], policy: Policy
) -> dict[str, list[Finding]]:
    seen: dict[tuple, str] = {}
    for h in history:
        seen.setdefault((h.employee_id, h.date, _norm_merchant(h.merchant), round(h.eur, 2)), h.id)
    out: dict[str, list[Finding]] = defaultdict(list)
    for line in lines:
        key = (line.employee_id, line.date, _norm_merchant(line.merchant), round(line.eur, 2))
        if key in seen:
            out[line.id].append(
                finding(policy, "6.1", Outcome.reject, f"Same employee, date, merchant and amount as {seen[key]}.")
            )
        else:
            seen[key] = line.id
    return out


def check_splits(lines: list[ExpenseLine], policy: Policy, exclude: set[str] = frozenset()) -> dict[str, list[Finding]]:
    """exclude: ids already rejected as duplicates; a copy is not part of a split."""
    limit = policy.p("2.1", "receipt_threshold_eur")
    groups: dict[tuple, list[ExpenseLine]] = defaultdict(list)
    for line in lines:
        if line.eur < limit and line.id not in exclude:
            groups[(line.employee_id, line.date, _norm_merchant(line.merchant))].append(line)
    out: dict[str, list[Finding]] = defaultdict(list)
    for group in groups.values():
        total = sum(g.eur for g in group)
        if len(group) >= 2 and total >= limit:
            ids = ", ".join(g.id for g in group)
            for g in group:
                out[g.id].append(
                    finding(
                        policy,
                        "6.2",
                        Outcome.flag,
                        f"{len(group)} lines at {g.merchant} on {g.date} ({ids}) "
                        f"total {_eur(total)}, each under {_eur(limit)}.",
                    )
                )
    return out


LINE_CHECKS: list[Callable[[ExpenseLine, Policy], list[Finding]]] = [
    check_receipt,
    check_deadline,
    check_purpose_present,
    check_currency,
    check_preapproval,
    check_meal_limit,
    check_client_meal,
    check_alcohol,
    check_hotel,
    check_flight,
    check_train,
    check_taxi,
    check_prohibited,
    check_weekend,
]

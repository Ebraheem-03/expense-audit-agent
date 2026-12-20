"""Data shapes for expense lines and audit results."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Category(StrEnum):
    meal = "meal"
    client_meal = "client_meal"
    hotel = "hotel"
    flight = "flight"
    train = "train"
    taxi = "taxi"
    supplies = "supplies"
    software = "software"
    other = "other"


class Outcome(StrEnum):
    """Ordered from mildest to strictest; the strictest finding decides a line."""

    approve = "approve"
    adjust = "adjust"
    flag = "flag"
    reject = "reject"

    @property
    def rank(self) -> int:
        return ["approve", "adjust", "flag", "reject"].index(self.value)


class ExpenseLine(BaseModel):
    id: str
    employee_id: str
    report_id: str = ""
    date: date
    submitted: date
    category: Category
    merchant: str
    description: str = ""
    business_purpose: str = ""
    amount: float = Field(gt=0, description="Amount in the original currency")
    currency: str = "EUR"
    fx_rate: float | None = Field(default=None, gt=0, description="EUR per unit of currency")
    amount_eur: float | None = Field(default=None, gt=0, description="Euro amount the employee claims")
    receipt: bool = True
    lost_receipt_declaration: bool = False
    meal_type: Literal["breakfast", "lunch", "dinner"] | None = None
    attendees: int = Field(default=1, ge=1)
    attendee_names: list[str] = Field(default_factory=list)
    alcohol_eur: float = Field(default=0.0, ge=0)
    city: str = ""
    nights: int | None = Field(default=None, ge=1)
    travel_class: Literal["economy", "premium_economy", "business", "first", "second"] | None = None
    duration_hours: float | None = Field(default=None, gt=0)
    trip_id: str = ""
    preapproval_id: str = ""

    @field_validator("currency")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.strip().upper()

    @property
    def eur(self) -> float:
        """The euro amount the audit works with: the claimed amount, else derived."""
        if self.amount_eur is not None:
            return round(self.amount_eur, 2)
        if self.currency == "EUR":
            return round(self.amount, 2)
        if self.fx_rate:
            return round(self.amount * self.fx_rate, 2)
        return round(self.amount, 2)


class Finding(BaseModel):
    rule: str = Field(description="Policy clause id, e.g. '3.1'")
    title: str
    outcome: Outcome
    message: str
    clause_text: str
    source: str = Field(default="rule", description="'rule', 'judge:heuristic' or 'judge:llm'")
    payable_eur: float | None = Field(
        default=None, description="For adjustments: the most this clause allows to be paid"
    )


class LineResult(BaseModel):
    line_id: str
    decision: Outcome
    claimed_eur: float
    payable_eur: float
    findings: list[Finding]


class ReportSummary(BaseModel):
    lines: int
    claimed_eur: float
    payable_eur: float
    cut_eur: float
    held_eur: float
    rejected_eur: float
    counts: dict[str, int]


class AuditResult(BaseModel):
    policy_version: str
    judge: str
    summary: ReportSummary
    results: list[LineResult]

from __future__ import annotations

import pytest

from expense_audit.models import ExpenseLine
from expense_audit.policy import default_policy


@pytest.fixture
def policy():
    return default_policy()


@pytest.fixture
def make_line():
    """Build a compliant line, then override what a test needs."""
    counter = {"n": 0}

    def _make(**kw) -> ExpenseLine:
        counter["n"] += 1
        base = {
            "id": f"T{counter['n']:03d}",
            "employee_id": "E900",
            "date": "2026-03-04",  # a Wednesday
            "submitted": "2026-03-09",
            "category": "supplies",
            "merchant": "Paperworks",
            "amount": 18.0,
            "business_purpose": "Materials for the Corvid Energy workshop on 4 March",
        }
        base.update(kw)
        return ExpenseLine(**base)

    return _make

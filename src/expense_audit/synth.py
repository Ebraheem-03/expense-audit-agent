"""Seeded synthetic expense reports with known violations.

Every clean line is built to pass every clause. Violations are then injected one
per line, and each injection records the clause it breaks, so each line carries
its expected decision and the exact set of clauses that should fire. All names,
merchants and clients are invented.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta

from .models import ExpenseLine, Outcome

EMPLOYEES = {
    "E101": "Lena Hartmann",
    "E102": "Jonas Weber",
    "E103": "Amira Yilmaz",
    "E104": "Paul Richter",
    "E105": "Sofia Brandt",
    "E106": "Daniel Okafor",
    "E107": "Mara Lindqvist",
    "E108": "Tobias Keller",
    "E109": "Hana Novak",
    "E110": "Felix Moreau",
    "E111": "Nadia Rahman",
    "E112": "Lukas Berger",
}
CLIENTS = [
    "Northgate Logistics",
    "Brightwater Insurance",
    "Altmann Retail",
    "Corvid Energy",
    "Halden Pharma",
    "Silverline Freight",
    "Tanaka Robotics",
    "Vireo Health",
]
CITIES_A = ["Munich", "Frankfurt", "Hamburg", "London", "Paris", "Zurich", "Amsterdam"]
CITIES_B = ["Leipzig", "Nuremberg", "Stuttgart", "Cologne", "Vienna", "Prague", "Lyon", "Gdansk"]
FX = {"GBP": 1.17, "USD": 0.92, "CHF": 1.06, "PLN": 0.23, "CZK": 0.04}
RESTAURANTS = [
    "Zum Goldenen Hirsch",
    "Trattoria Lucca",
    "Brasserie Lumière",
    "Kantine 7",
    "Café Mira",
    "Osteria Nonna",
    "The Copper Kettle",
    "Bistro Elf",
    "Saigon Kitchen",
    "Lindenhof Stube",
]
HOTELS = [
    "Hotel Arkade",
    "Parkhotel Linde",
    "City Inn Central",
    "Hotel am Markt",
    "Riverside Suites",
    "Hotel Merian",
    "Novum Plaza",
]
AIRLINES = ["SkyLark Air", "Nordwind Airways", "Aurelia Airlines"]
RAIL = ["DB Fernverkehr", "ÖBB", "Eurostar", "SNCF Voyageurs"]
TAXIS = ["FreeNow", "Taxi Zentrale", "Uber", "Bolt"]
SUPPLIES = ["Bürobedarf Schulz", "Paperworks", "Staples Office", "Conrad Electronic"]
SOFTWARE = ["JetBrains", "Figma", "GitHub", "Atlassian", "Notion Labs"]


@dataclass
class Labelled:
    line: ExpenseLine
    rules: set[str] = field(default_factory=set)
    decision: Outcome = Outcome.approve

    def add(self, rule: str, outcome: Outcome) -> None:
        self.rules.add(rule)
        if outcome.rank > self.decision.rank:
            self.decision = outcome

    def to_json(self) -> dict:
        return {
            "line": self.line.model_dump(mode="json"),
            "expected": {"decision": self.decision.value, "rules": sorted(self.rules)},
        }


class Generator:
    def __init__(self, seed: int = 20261220) -> None:
        self.r = random.Random(seed)
        self._n = 0

    # ------------------------------------------------------------- helpers
    def _id(self) -> str:
        self._n += 1
        return f"L{self._n:05d}"

    def _money(self, lo: float, hi: float) -> float:
        return round(self.r.uniform(lo, hi), 2)

    def _weekday(self, start: date, span: int) -> date:
        while True:
            d = start + timedelta(days=self.r.randrange(span))
            if d.weekday() < 5:
                return d

    def _line(self, **kw) -> ExpenseLine:
        kw.setdefault("receipt", True)
        return ExpenseLine(id=self._id(), **kw)

    # ------------------------------------------------------------- report
    def report(self, report_id: str, employee: str, start: date) -> list[Labelled]:
        r = self.r
        client = r.choice(CLIENTS)
        tier_a = r.random() < 0.5
        city = r.choice(CITIES_A if tier_a else CITIES_B)
        cap = 180 if tier_a else 130
        trip_start = start
        while trip_start.weekday() >= 5:
            trip_start += timedelta(days=1)
        nights = r.randint(1, 4)
        trip_end = trip_start + timedelta(days=nights)
        trip_id = f"T-{report_id}"
        submitted = trip_end + timedelta(days=r.randint(2, 30))
        base = dict(employee_id=employee, report_id=report_id, submitted=submitted)
        used: set[tuple[date, str]] = set()  # (day, merchant) pairs, to avoid accidental 6.2 groups

        def pick(pool: list[str], day: date) -> str:
            options = [m for m in pool if (day, m) not in used] or pool
            m = r.choice(options)
            used.add((day, m))
            return m

        lines: list[ExpenseLine] = []
        mode = r.choice(["flight", "train"])
        if mode == "flight":
            hours = r.choice([1.2, 1.5, 2.0, 2.5])
            lines.append(
                self._line(
                    **base,
                    date=trip_start,
                    category="flight",
                    merchant=r.choice(AIRLINES),
                    description=f"Return flight to {city}, economy",
                    amount=self._money(120, 480),
                    travel_class="economy",
                    duration_hours=hours,
                    trip_id=trip_id,
                    business_purpose=f"Travel to {city} for the {client} data platform workshop",
                )
            )
        else:
            hours = r.choice([2.5, 3.5, 4.5, 5.5])
            cls = "first" if hours > 4 and r.random() < 0.4 else "second"
            lines.append(
                self._line(
                    **base,
                    date=trip_start,
                    category="train",
                    merchant=r.choice(RAIL),
                    description=f"Train to {city}, {cls} class",
                    amount=self._money(60, 190),
                    travel_class=cls,
                    duration_hours=hours,
                    trip_id=trip_id,
                    business_purpose=f"Travel to {city} for the {client} data platform workshop",
                )
            )
        lines.append(
            self._line(
                **base,
                date=trip_end,
                category="hotel",
                merchant=r.choice(HOTELS),
                city=city,
                description=f"Room, {nights} night(s)",
                nights=nights,
                amount=round(self._money(cap * 0.55, cap * 0.97) * nights, 2),
                trip_id=trip_id,
                business_purpose=f"Accommodation in {city} during the {client} workshop",
            )
        )
        for i in range(nights):
            day = trip_start + timedelta(days=i)
            meal = r.choice(["lunch", "dinner"])
            limit = 25 if meal == "lunch" else 50
            lines.append(
                self._line(
                    **base,
                    date=day,
                    category="meal",
                    meal_type=meal,
                    merchant=pick(RESTAURANTS, day),
                    description=f"{meal.title()}, 1 person",
                    amount=self._money(limit * 0.35, limit * 0.95),
                    trip_id=trip_id,
                    business_purpose=f"{meal.title()} on day {i + 1} of the {client} workshop trip",
                )
            )
        if r.random() < 0.6:
            day = trip_start + timedelta(days=r.randrange(nights))
            n = r.randint(2, 4)
            amt = self._money(40 * n, 82 * n)
            alcohol = round(amt * r.uniform(0, 0.25), 2) if r.random() < 0.6 else 0.0
            lines.append(
                self._line(
                    **base,
                    date=day,
                    category="client_meal",
                    merchant=pick(RESTAURANTS, day),
                    description=f"Dinner, {n} people",
                    amount=amt,
                    attendees=n,
                    alcohol_eur=alcohol,
                    attendee_names=[EMPLOYEES[employee]] + [f"Guest {k} ({client})" for k in range(1, n)],
                    trip_id=trip_id,
                    business_purpose=f"Dinner with the {client} project team after the workshop",
                )
            )
        for _ in range(r.randint(1, 2)):
            day = trip_start + timedelta(days=r.randrange(nights + 1))
            amt = self._money(9, 58)
            lines.append(
                self._line(
                    **base,
                    date=day,
                    category="taxi",
                    merchant=pick(TAXIS, day),
                    description=f"Taxi in {city}",
                    amount=amt,
                    receipt=amt >= 25 or r.random() < 0.7,
                    trip_id=trip_id,
                    business_purpose=f"Taxi between hotel and the {client} office in {city}",
                )
            )
        if r.random() < 0.5:
            day = self._weekday(trip_end + timedelta(days=1), 10)
            if day < submitted:
                lines.append(
                    self._line(
                        **base,
                        date=day,
                        category="supplies",
                        merchant=pick(SUPPLIES, day),
                        description="Whiteboard markers and flip-chart pads",
                        amount=self._money(12, 70),
                        business_purpose=f"Materials for the {client} follow-up workshop sessions",
                    )
                )
        if r.random() < 0.3:
            day = self._weekday(trip_end + timedelta(days=1), 10)
            if day < submitted:
                lines.append(
                    self._line(
                        **base,
                        date=day,
                        category="software",
                        merchant=pick(SOFTWARE, day),
                        description="Monthly licence, one seat",
                        amount=self._money(10, 60),
                        business_purpose=f"Design tool seat for the {client} dashboard prototype",
                    )
                )
        if r.random() < 0.25:
            # A clean foreign-currency line: correct rate, claimed euro amount within 1%.
            cur = r.choice(list(FX))
            pool = [x for x in lines[2:] if x.receipt] or lines[:1]
            l0 = r.choice(pool)
            eur = l0.amount
            amount = round(eur / FX[cur], 2)
            l0.currency, l0.fx_rate, l0.amount = cur, FX[cur], amount
            l0.amount_eur = round(amount * FX[cur] * r.uniform(0.992, 1.008), 2)
        return [Labelled(line) for line in lines]

    # ------------------------------------------------------------- injections
    def inject(self, report: list[Labelled], rate: float) -> list[Labelled]:
        r = self.r
        injections = [
            self._no_receipt,
            self._lost_receipt,
            self._late,
            self._no_purpose,
            self._vague_purpose,
            self._fx_wrong,
            self._fx_missing,
            self._big_no_preapproval,
            self._meal_over,
            self._client_no_names,
            self._client_over,
            self._alcohol_meal,
            self._alcohol_share,
            self._hotel_over,
            self._business_class,
            self._premium_short,
            self._train_first_short,
            self._taxi_big,
            self._prohibited,
            self._weekend,
        ]
        out = list(report)
        clean = [x for x in out if not x.rules]
        r.shuffle(clean)
        for item in clean:
            if r.random() < rate:
                inj = r.choice(injections)
                inj(item)
        # Cross-line injections add new lines.
        if r.random() < rate:
            # Only lines of EUR 25+ are copied: two identical small lines would also form a 6.2 split group.
            pool = [x for x in report if not x.rules and x.line.eur >= 25]
            if pool:
                out.append(self._duplicate(r.choice(pool)))
        if r.random() < rate * 0.6:
            out.extend(self._split(report[0].line))
        return out

    def _set(self, item: Labelled, rule: str, outcome: Outcome, **changes) -> None:
        data = item.line.model_dump()
        data.update(changes)
        item.line = ExpenseLine(**data)
        item.add(rule, outcome)

    def _no_receipt(self, it: Labelled) -> None:
        if it.line.eur >= 25:
            self._set(it, "2.1", Outcome.reject, receipt=False)

    def _lost_receipt(self, it: Labelled) -> None:
        if it.line.eur >= 25:
            self._set(it, "2.1", Outcome.flag, receipt=False, lost_receipt_declaration=True)

    def _late(self, it: Labelled) -> None:
        self._set(it, "2.2", Outcome.reject, submitted=it.line.date + timedelta(days=self.r.randint(61, 150)))

    def _no_purpose(self, it: Labelled) -> None:
        self._set(it, "2.3", Outcome.reject, business_purpose="")

    def _vague_purpose(self, it: Labelled) -> None:
        self._set(
            it,
            "2.3",
            Outcome.flag,
            business_purpose=self.r.choice(
                [
                    "Misc",
                    "Business",
                    "meeting",
                    "Travel expenses",
                    "Client lunch",
                    "work stuff",
                    "Team dinner",
                    "various",
                ]
            ),
        )

    def _fx_wrong(self, it: Labelled) -> None:
        cur = self.r.choice(list(FX))
        amount = round(it.line.eur / FX[cur], 2)
        claimed = round(amount * FX[cur] * self.r.choice([1.05, 1.08, 1.12, 0.9]), 2)
        if it.line.category.value in ("meal", "client_meal", "hotel", "taxi") or claimed > 1000:
            return  # a higher claimed euro amount could also break a limit; keep injections single-clause
        self._set(it, "2.4", Outcome.flag, currency=cur, fx_rate=FX[cur], amount=amount, amount_eur=claimed)

    def _fx_missing(self, it: Labelled) -> None:
        cur = self.r.choice(list(FX))
        if it.line.currency != "EUR":
            return
        self._set(
            it,
            "2.4",
            Outcome.flag,
            currency=cur,
            fx_rate=None,
            amount_eur=it.line.eur,
            amount=round(it.line.eur / FX[cur], 2),
        )

    def _big_no_preapproval(self, it: Labelled) -> None:
        if it.line.category.value == "flight" and it.line.currency == "EUR":
            self._set(
                it,
                "2.5",
                Outcome.flag,
                amount=self._money(1050, 1900),
                amount_eur=None,
                description="Return flight, economy, booked late",
            )

    def _meal_over(self, it: Labelled) -> None:
        line = it.line
        if line.category.value == "meal" and line.meal_type and line.currency == "EUR":
            limit = {"breakfast": 15, "lunch": 25, "dinner": 50}[line.meal_type]
            self._set(it, "3.1", Outcome.adjust, amount=self._money(limit * 1.1, limit * 1.8))

    def _client_no_names(self, it: Labelled) -> None:
        if it.line.category.value == "client_meal":
            self._set(it, "3.2", Outcome.flag, attendee_names=[])

    def _client_over(self, it: Labelled) -> None:
        line = it.line
        if line.category.value == "client_meal" and line.currency == "EUR":
            amt = self._money(95 * line.attendees, 130 * line.attendees)
            self._set(it, "3.2", Outcome.adjust, amount=amt, alcohol_eur=round(amt * 0.1, 2))

    def _alcohol_meal(self, it: Labelled) -> None:
        line = it.line
        if line.category.value == "meal" and line.currency == "EUR":
            self._set(
                it,
                "3.3",
                Outcome.adjust,
                alcohol_eur=round(line.eur * 0.2, 2),
                amount=line.amount + round(line.eur * 0.2, 2),
            )

    def _alcohol_share(self, it: Labelled) -> None:
        line = it.line
        if line.category.value == "client_meal" and line.currency == "EUR":
            self._set(it, "3.3", Outcome.flag, alcohol_eur=round(line.eur * self.r.uniform(0.35, 0.55), 2))

    def _hotel_over(self, it: Labelled) -> None:
        line = it.line
        if line.category.value == "hotel" and line.currency == "EUR":
            nights = line.nights or 1
            hi = min(290.0, 990.0 / nights)  # stay under the 2.5 pre-approval line
            self._set(it, "4.1", Outcome.adjust, amount=round(self._money(205, hi) * nights, 2))

    def _business_class(self, it: Labelled) -> None:
        if it.line.category.value == "flight":
            self._set(
                it,
                "4.2",
                Outcome.reject,
                travel_class="business",
                description=it.line.description.replace("economy", "business"),
            )

    def _premium_short(self, it: Labelled) -> None:
        if it.line.category.value == "flight":
            self._set(
                it,
                "4.2",
                Outcome.reject,
                travel_class="premium_economy",
                description=it.line.description.replace("economy", "premium economy"),
            )

    def _train_first_short(self, it: Labelled) -> None:
        if it.line.category.value == "train":
            self._set(
                it,
                "4.3",
                Outcome.flag,
                travel_class="first",
                duration_hours=self.r.choice([1.5, 2.5, 3.5]),
                description=it.line.description.replace("second", "first"),
            )

    def _taxi_big(self, it: Labelled) -> None:
        if it.line.category.value == "taxi" and it.line.currency == "EUR":
            self._set(it, "4.4", Outcome.flag, amount=self._money(85, 160), receipt=True)

    def _prohibited(self, it: Labelled) -> None:
        if it.line.category.value in ("supplies", "other", "taxi"):
            what = self.r.choice(
                [
                    ("other", "Hotel minibar", "Minibar, 2 items"),
                    ("other", "Stadt Ordnungsamt", "Parking fine, Leopoldstraße"),
                    ("other", "Airport Spa", "Spa treatment"),
                    ("supplies", "Museum Shop", "Souvenir mugs"),
                ]
            )
            self._set(it, "5.1", Outcome.reject, category=what[0], merchant=what[1], description=what[2])

    def _weekend(self, it: Labelled) -> None:
        line = it.line
        if line.category.value in ("supplies", "software") and not line.trip_id:
            d = line.date
            while d.weekday() != 5:
                d += timedelta(days=1)
            if d < line.submitted:
                self._set(it, "6.3", Outcome.flag, date=d)

    def _duplicate(self, src: Labelled) -> Labelled:
        copy = src.line.model_copy(update={"id": self._id()})
        item = Labelled(copy)
        # A copy also carries whatever the source breaks; 6.1 is added on top.
        for rule in src.rules:
            item.rules.add(rule)
        item.decision = src.decision
        item.add("6.1", Outcome.reject)
        return item

    def _split(self, first: ExpenseLine) -> list[Labelled]:
        day = self._weekday(first.date, 3)
        if first.trip_id:
            day = first.date
        parts = [self._money(9, 20) for _ in range(self.r.randint(2, 3))]
        while sum(parts) < 25:
            parts.append(self._money(9, 20))
        out = []
        for amt in parts:
            line = self._line(
                employee_id=first.employee_id,
                report_id=first.report_id,
                submitted=day + timedelta(days=10),
                date=day,
                category="supplies",
                merchant="Elektro Pfister",
                description="Cables and adapters",
                amount=amt,
                receipt=False,
                trip_id=first.trip_id,
                business_purpose="Adapters for the client demo laptop setup",
            )
            item = Labelled(line)
            item.add("6.2", Outcome.flag)
            out.append(item)
        return out


def generate(reports: int = 200, seed: int = 20261220, rate: float = 0.25) -> list[list[Labelled]]:
    g = Generator(seed)
    start = date(2026, 1, 5)
    out = []
    emps = list(EMPLOYEES)
    for i in range(reports):
        emp = emps[i % len(emps)]
        begin = start + timedelta(days=g.r.randrange(0, 300))
        rep = g.report(f"R{i + 1:04d}", emp, begin)
        out.append(g.inject(rep, rate))
    return out

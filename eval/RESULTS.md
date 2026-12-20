# Evaluation results

Judge: `heuristic`. Produced by `expense-audit eval --reports 300 --seed 20261220`; rerun it to get the same numbers.

## Hard cases (written from the policy text)

- Decision correct: 56/58 (96.6%)
- Decision and every cited clause correct: 56/58 (96.6%)
- Lines that break the policy and were not approved: 33/35 (94.3%)
- Compliant lines wrongly stopped: 0/23 (0.0%)
- Payable amount correct where the case states one: 5/5 (100.0%)

Misses:

| Case | What it tests | Expected | Got |
| --- | --- | --- | --- |
| H42 | In-room movie described in other words; the term list cannot see it | reject ['5.1'] | approve [] |
| H58 | Personal shopping described without any listed word | reject ['5.1'] | approve [] |

## Generated set (synthetic, seeded)

300 reports, 2392 lines, 393 with an injected violation.
This set checks the code against the policy at scale. It is not an independent test:
the generator and the rules were written by the same person.

- Decision correct: 2392/2392 (100.0%)
- Decision and every cited clause correct: 2392/2392 (100.0%)

Decisions (rows expected, columns given):

| | approve | adjust | flag | reject |
| --- | --- | --- | --- | --- |
| approve | 1999 | 0 | 0 | 0 |
| adjust | 0 | 18 | 0 | 0 |
| flag | 0 | 0 | 203 | 0 |
| reject | 0 | 0 | 0 | 172 |

Per clause:

| Clause | Found | Missed | Wrongly raised | Precision | Recall |
| --- | --- | --- | --- | --- | --- |
| 2.1 | 37 | 0 | 0 | 1.000 | 1.000 |
| 2.2 | 33 | 0 | 0 | 1.000 | 1.000 |
| 2.3 | 54 | 0 | 0 | 1.000 | 1.000 |
| 2.4 | 41 | 0 | 0 | 1.000 | 1.000 |
| 2.5 | 2 | 0 | 0 | 1.000 | 1.000 |
| 3.1 | 8 | 0 | 0 | 1.000 | 1.000 |
| 3.2 | 3 | 0 | 0 | 1.000 | 1.000 |
| 3.3 | 8 | 0 | 0 | 1.000 | 1.000 |
| 4.1 | 3 | 0 | 0 | 1.000 | 1.000 |
| 4.2 | 6 | 0 | 0 | 1.000 | 1.000 |
| 4.3 | 3 | 0 | 0 | 1.000 | 1.000 |
| 4.4 | 2 | 0 | 0 | 1.000 | 1.000 |
| 5.1 | 6 | 0 | 0 | 1.000 | 1.000 |
| 6.1 | 75 | 0 | 0 | 1.000 | 1.000 |
| 6.2 | 109 | 0 | 0 | 1.000 | 1.000 |
| 6.3 | 3 | 0 | 0 | 1.000 | 1.000 |

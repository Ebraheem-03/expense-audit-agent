# Expense audit agent

Checks each expense line against a written policy and explains every decision, clause by clause. It runs entirely on your own machine, with no account and no network calls.

![Demo page: a 13-line report audited against the policy](docs/demo.png)

Every line gets one of four outcomes: **approved**, **adjusted** (paid up to the limit), **flagged** (held for a person) or **rejected**. Each outcome cites the numbered clause it comes from, quotes that clause, and shows the figures it checked ("EUR 204.00 a night in Munich is above EUR 180.00").

## Who decides

A language model may raise a flag. Only the written policy may reject a line or cut what is paid.

The arithmetic clauses (limits, dates, classes, duplicates) are plain code in [`rules.py`](src/expense_audit/rules.py). Two questions need reading: whether a business purpose is specific enough to check, and whether a description is a prohibited item worded in a way the term list misses. A judge answers those. The judge can be an offline heuristic or a local model. Whatever it says, [`engine.py`](src/expense_audit/engine.py) caps its finding at "flag" and ignores any amount it suggests. A test makes a judge try to reject a line and checks that the engine refuses.

```mermaid
flowchart LR
  A[Report: JSON or CSV] --> B[Line checks<br/>2.1 to 5.1, 6.3]
  A --> C[Cross-line checks<br/>6.1 duplicates, 6.2 splits]
  A --> D[Judge<br/>offline heuristic or local model]
  P[(policy.md + rules.yaml)] --> B & C & D
  B --> E{Engine<br/>strictest outcome wins}
  C --> E
  D -- capped at flag --> E
  E --> F[Decision, payable amount,<br/>cited clauses]
```

## Run it

You need Python 3.11 or newer.

```bash
git clone https://github.com/Ebraheem-03/expense-audit-agent
cd expense-audit-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
expense-audit serve          # open http://127.0.0.1:8000
```

The page loads a sample report (a fictional Munich trip) and audits it. Click a line to see the clauses behind its decision, and click a clause number to find it in the policy. You can also upload your own CSV (the **CSV template** button gives the columns) or paste JSON.

From the terminal:

```bash
expense-audit audit examples/sample_report.csv
expense-audit audit report.json --history earlier_claims.json --format json
expense-audit generate --reports 50 --out data/generated.jsonl
expense-audit eval
```

**On a MacBook:** the steps above work as written in Terminal. If `python3 --version` shows something older than 3.11, install a newer one with `brew install python@3.12`.

**On an iPhone:** the agent can't run on the phone, but you can use the page from it. Start the server on your Mac with `expense-audit serve --host 0.0.0.0`, find the Mac's address under System Settings > Wi-Fi > Details, and open `http://<that address>:8000` in Safari on the same Wi-Fi network. The layout is built for phone screens.

## Using a local model as the judge

Choose **Local model** on the page, or pass `--judge llm`. The judge talks to any OpenAI-compatible chat endpoint. The default is [Ollama](https://ollama.com) on `http://localhost:11434/v1`:

```bash
brew install ollama        # macOS
ollama serve &
ollama pull llama3.2:3b
expense-audit audit examples/sample_report.csv --judge llm
```

Point it elsewhere with `EXPENSE_AUDIT_LLM_URL`, `EXPENSE_AUDIT_LLM_MODEL` and `EXPENSE_AUDIT_LLM_KEY` (LM Studio and llama.cpp servers work the same way). If no model answers, or the answer isn't valid JSON of the expected shape, the line falls back to the offline heuristic and the finding says so.

## Results

These come from `expense-audit eval`, which writes [`eval/RESULTS.md`](eval/RESULTS.md). A test fails if the committed numbers differ from a fresh run.

**58 hard cases**, written from the policy text to probe boundaries (EUR 25.00 exactly, day 60 against day 61), wording traps ("Spar" isn't "spa", a hotel named "Kurhaus Spa Hotel" isn't a spa charge, "Café Mira" and "Cafe Mira" are the same merchant) and multi-clause lines. With the offline judge:

| Measure | Result |
| --- | --- |
| Decision correct | 56/58 |
| Lines that break the policy and were not approved | 33/35 |
| Compliant lines wrongly stopped | 0/23 |
| Payable amount correct where stated | 5/5 |

Both misses were written to fail: they describe a prohibited item without any listed word ("Film rental on the room TV", "Shirt and trousers"), and the offline term list can't see them. A local model can flag such lines but, by design, never reject them.

**Generated set**: 300 seeded synthetic reports, 2,392 lines, 393 with an injected violation covering all 16 clauses. The engine matches every label. Because the same person wrote the generator and the rules, this only shows the code and the policy agree with each other; the hard cases are the real test.

## Known limits

- The local-model judge is tested against a stubbed server, not measured against a real model yet. `expense-audit eval --judge llm` produces those numbers once a model is running.
- Prohibited items are found by whole-word matching on a short term list. Paraphrases get through unless a model judge is on.
- The policy, company, people and data are all invented. A real deployment would load its own `policy.md` and `rules.yaml`, and would read receipts (OCR) rather than trust the claimed amounts.
- History for duplicate checks is passed in by the caller. Nothing is stored.

## Layout

```
src/expense_audit/
  policy/policy.md      the written policy (the clauses that get cited)
  policy/rules.yaml     its limits, keyed by clause; tests check both name the same clauses
  rules.py              one function per clause
  judge.py              offline heuristic and local-model judges (flag only)
  engine.py             runs the checks, applies "strictest wins", totals the report
  synth.py              seeded synthetic reports with labelled violations
  evaluate.py           both eval sets, writes eval/RESULTS.md
  api.py, static/       local API and demo page (fonts bundled, no external requests)
eval/hard_cases.jsonl   the 58 hand-written cases
tests/                  pytest suite
```

## License

MIT. Fonts in `static/fonts` are under the SIL Open Font License.

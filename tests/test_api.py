from __future__ import annotations

from fastapi.testclient import TestClient

from expense_audit.api import MAX_LINES, app
from expense_audit.evaluate import ROOT

client = TestClient(app)


def _line(i: int = 1, **kw) -> dict:
    d = {
        "id": f"A{i}",
        "employee_id": "E1",
        "date": "2026-03-04",
        "submitted": "2026-03-06",
        "category": "supplies",
        "merchant": "Paperworks",
        "amount": 12.5,
        "business_purpose": "Materials for the Corvid Energy workshop",
    }
    d.update(kw)
    return d


def test_health_and_policy():
    assert client.get("/api/health").json()["ok"] is True
    p = client.get("/api/policy").json()
    assert p["company"] == "Kestrel Analytics GmbH"
    assert {c["id"] for c in p["clauses"]} >= {"2.1", "6.3"}
    assert p["markdown"].startswith("# Kestrel")


def test_sample_round_trip():
    sample = client.get("/api/sample").json()
    r = client.post("/api/audit", json={"lines": sample["lines"]})
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["lines"] == len(sample["lines"])
    assert body["judge"] == "heuristic"
    assert body["results"][0]["findings"] == [] or body["results"][0]["findings"][0]["clause_text"]


def test_findings_carry_clause_text():
    r = client.post("/api/audit", json={"lines": [_line(category="other", description="Minibar")]}).json()
    f = r["results"][0]["findings"][0]
    assert f["rule"] == "5.1" and "minibar" in f["clause_text"].lower()


def test_csv_endpoint():
    csv = (ROOT / "examples" / "sample_report.csv").read_bytes()
    r = client.post("/api/audit.csv", content=csv, headers={"content-type": "text/csv"})
    assert r.status_code == 200 and r.json()["summary"]["lines"] == 13


def test_bad_input_is_a_clear_422():
    assert client.post("/api/audit", json={"lines": []}).status_code == 422
    assert client.post("/api/audit", json={"lines": [_line(amount=-3)]}).status_code == 422
    assert client.post("/api/audit", json={"lines": [_line(), _line()]}).status_code == 422  # duplicate ids
    r = client.post("/api/audit.csv", content=b"id,amount\nX,notanumber\n")
    assert r.status_code == 422 and "CSV" in r.json()["detail"]
    assert client.post("/api/audit.csv", content=b"id,amount\n").status_code == 422


def test_csv_template_matches_the_example():
    served = client.get("/static/sample_report.csv").content
    assert served == (ROOT / "examples" / "sample_report.csv").read_bytes()


def test_no_cdn_docs_pages():
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 200


def test_line_limit():
    lines = [_line(i) for i in range(MAX_LINES + 1)]
    assert client.post("/api/audit", json={"lines": lines}).status_code == 422


def test_demo_page_and_assets_served():
    page = client.get("/")
    assert page.status_code == 200 and "Expense audit" in page.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/fonts/LibreCaslonText.ttf").status_code == 200


def test_page_loads_nothing_from_other_hosts():
    page = client.get("/").text + client.get("/static/app.js").text + client.get("/static/style.css").text
    page = page.replace("http://www.w3.org/2000/svg", "")  # an XML namespace, not a request
    assert "http://" not in page
    assert "https://" not in page

"""Local HTTP API and demo page.  Run with:  expense-audit serve"""

from __future__ import annotations

import json
from importlib.resources import files
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from .engine import audit
from .io import lines_from_csv
from .judge import make_judge
from .models import AuditResult, ExpenseLine
from .policy import default_policy

PKG = files("expense_audit")
STATIC = PKG / "static"
MAX_LINES = 500


class AuditRequest(BaseModel):
    lines: list[ExpenseLine] = Field(min_length=1, max_length=MAX_LINES)
    history: list[ExpenseLine] = Field(default_factory=list, max_length=5000)
    judge: Literal["heuristic", "llm"] = "heuristic"


def create_app() -> FastAPI:
    app = FastAPI(
        title="Expense audit agent",
        version="0.1.0",
        description="Checks expense lines against a written policy and explains every decision.",
        # The built-in docs pages load scripts from a CDN; this app stays fully local.
        docs_url=None,
        redoc_url=None,
    )
    app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(str(STATIC / "index.html"))

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "policy_version": default_policy().version}

    @app.get("/api/policy")
    def policy() -> dict:
        p = default_policy()
        return {
            "company": p.company,
            "version": p.version,
            "clauses": [{"id": c.id, "title": c.title, "text": c.text} for c in p.clauses.values()],
            "markdown": (PKG / "policy" / "policy.md").read_text(encoding="utf-8"),
        }

    @app.get("/api/sample")
    def sample() -> dict:
        return json.loads((PKG / "data" / "sample_report.json").read_text(encoding="utf-8"))

    @app.post("/api/audit", response_model=AuditResult)
    def run_audit(req: AuditRequest) -> AuditResult:
        try:
            return audit(req.lines, history=req.history, judge=make_judge(req.judge))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/audit.csv", response_model=AuditResult)
    async def run_audit_csv(request: Request, judge: Literal["heuristic", "llm"] = "heuristic") -> AuditResult:
        body = await request.body()
        if len(body) > 2_000_000:
            raise HTTPException(status_code=413, detail="CSV larger than 2 MB")
        try:
            lines = lines_from_csv(body.decode("utf-8-sig"))
        except (ValidationError, UnicodeDecodeError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=f"Could not read the CSV: {exc}") from exc
        if not lines:
            raise HTTPException(status_code=422, detail="The CSV has no lines")
        if len(lines) > MAX_LINES:
            raise HTTPException(status_code=413, detail=f"At most {MAX_LINES} lines per request")
        try:
            return audit(lines, judge=make_judge(judge))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.exception_handler(ValidationError)
    async def _validation(_: Request, exc: ValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": exc.errors()})

    return app


app = create_app()

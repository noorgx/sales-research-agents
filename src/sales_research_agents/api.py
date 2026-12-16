"""HTTP API for the review screen. Model work never runs here: the API writes runs
and decisions to Postgres, and the worker does the rest.

POST /api/runs                    create a run (Idempotency-Key header honoured)
GET  /api/runs                    recent runs
GET  /api/runs/{id}               run, per-lead results, drafts, cost by step
POST /api/runs/{id}/review        approve / edit / reject each draft, then the worker resumes
GET  /api/prompts                 prompt versions with their latest eval scores
GET  /healthz, /metrics
Errors are RFC 9457 problem details.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from . import prompts, runs
from .container import ROOT, app_context
from .domain import Lead, ReviewDecision


class CreateRun(BaseModel):
    leads: list[Lead] = Field(min_length=1, max_length=runs.MAX_LEADS)
    prompt_set: str = "v2"


class Review(BaseModel):
    decisions: list[ReviewDecision] = Field(min_length=1)


STATE: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    with app_context() as (pool, graph, deps):
        STATE.update(pool=pool, graph=graph, deps=deps)
        yield
        STATE.clear()


app = FastAPI(title="Sales research agents", version="0.1.0", lifespan=lifespan)


def problem(status: int, title: str, detail: str) -> JSONResponse:
    return JSONResponse(
        {"type": "about:blank", "title": title, "status": status, "detail": detail},
        status_code=status,
        media_type="application/problem+json",
    )


@app.exception_handler(runs.RunError)
async def run_error(_: Request, e: runs.RunError) -> JSONResponse:
    return problem(e.status, e.title, e.detail)


@app.post("/api/runs", status_code=201)
def create_run(body: CreateRun, idempotency_key: Annotated[str | None, Header()] = None):
    run, created = runs.create(STATE["pool"], body.leads, body.prompt_set, idempotency_key)
    return JSONResponse(jsonable(run), status_code=201 if created else 200)


@app.get("/api/runs")
def list_runs():
    return [jsonable(r) for r in runs.recent(STATE["pool"])]


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    run = runs.get(STATE["pool"], run_id)
    if run is None:
        return problem(404, "Not found", "no such run")
    state = STATE["graph"].get_state({"configurable": {"thread_id": run_id}})
    values = state.values or {}
    by_step: dict[str, dict] = defaultdict(
        lambda: {"calls": 0, "input_tokens": 0, "output_tokens": 0, "usd": 0.0, "seconds": 0.0}
    )
    for u in values.get("usages", []):
        s = by_step[u["step"]]
        s["calls"] += 1
        for k in ("input_tokens", "output_tokens", "usd", "seconds"):
            s[k] += u[k]
    return {
        **jsonable(run),
        "results": values.get("results", []),
        "sent": values.get("sent", []),
        "cost_by_step": by_step,
        "waiting_for": list(state.next),
    }


@app.post("/api/runs/{run_id}/review", status_code=202)
def review(run_id: str, body: Review):
    return jsonable(runs.submit_review(STATE["pool"], run_id, body.decisions))


@app.get("/api/prompts")
def prompt_versions():
    results = {}
    for path in sorted((ROOT / "evals/results").glob("*__*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        results[path.stem] = {
            k: data[k]
            for k in (
                "prompt_version",
                "model",
                "score",
                "by_task",
                "tokens",
                "cost_usd",
                "estimated_cost_on_claude_opus_5_5_usd",
            )
            if k in data
        }
    return {"available": prompts.available(), "evals": results}


@app.get("/healthz")
def healthz():
    with STATE["pool"].connection() as conn:
        conn.execute("SELECT 1")
    return {"ok": True}


@app.get("/metrics")
def metrics():
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def jsonable(row: dict) -> dict:
    return json.loads(json.dumps(row, default=str))


def main() -> None:
    import uvicorn

    uvicorn.run("sales_research_agents.api:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()

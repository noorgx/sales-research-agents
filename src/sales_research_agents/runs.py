"""Run lifecycle on Postgres: create, claim (SKIP LOCKED), park at review, resume, finish."""

from __future__ import annotations

import json
import uuid
from typing import Any

from psycopg_pool import ConnectionPool

from .domain import Lead, ReviewDecision
from .prompts import available

MAX_LEADS = 200


class RunError(ValueError):
    def __init__(self, status: int, title: str, detail: str):
        super().__init__(detail)
        self.status, self.title, self.detail = status, title, detail


def create(pool: ConnectionPool, leads: list[Lead], prompt_set: str, idempotency_key: str | None) -> tuple[dict, bool]:
    """Returns (run, created). The same idempotency key returns the existing run."""
    if not leads or len(leads) > MAX_LEADS:
        raise RunError(422, "Invalid leads", f"send 1 to {MAX_LEADS} leads")
    if prompt_set not in available():
        raise RunError(422, "Unknown prompt set", f"available: {', '.join(available())}")
    unique = {lead.domain.lower(): lead for lead in leads}
    payload = json.dumps([lead.model_dump() for lead in unique.values()])
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO runs (id, idempotency_key, status, prompt_set, leads) VALUES (%s, %s, 'queued', %s, %s::jsonb) "
            "ON CONFLICT (idempotency_key) DO NOTHING RETURNING *",
            (uuid.uuid4(), idempotency_key, prompt_set, payload),
        ).fetchone()
        if row:
            return row, True
        return conn.execute("SELECT * FROM runs WHERE idempotency_key = %s", (idempotency_key,)).fetchone(), False


def get(pool: ConnectionPool, run_id: str) -> dict | None:
    with pool.connection() as conn:
        return conn.execute("SELECT * FROM runs WHERE id = %s", (run_id,)).fetchone()


def recent(pool: ConnectionPool, limit: int = 50) -> list[dict]:
    with pool.connection() as conn:
        return conn.execute(
            "SELECT id, status, prompt_set, jsonb_array_length(leads) AS leads, cost_usd, created_at "
            "FROM runs ORDER BY created_at DESC LIMIT %s",
            (limit,),
        ).fetchall()


def submit_review(pool: ConnectionPool, run_id: str, decisions: list[ReviewDecision]) -> dict:
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE runs SET decisions = %s::jsonb, status = 'resume_queued', updated_at = now() "
            "WHERE id = %s AND status = 'awaiting_review' RETURNING *",
            (json.dumps([d.model_dump() for d in decisions]), run_id),
        ).fetchone()
    if row is None:
        current = get(pool, run_id)
        if current is None:
            raise RunError(404, "Not found", "no such run")
        raise RunError(409, "Not waiting for review", f"run is {current['status']}")
    return row


def claim(pool: ConnectionPool, lock_seconds: int = 900) -> dict | None:
    """One run for this worker. A run whose worker died is claimed again after its lock expires."""
    with pool.connection() as conn:
        return conn.execute(
            """UPDATE runs SET status = CASE WHEN status = 'resume_queued' THEN 'resume_queued' ELSE 'running' END,
                   locked_until = now() + make_interval(secs => %s), attempts = attempts + 1, updated_at = now()
               WHERE id = (SELECT id FROM runs
                           WHERE status IN ('queued','resume_queued')
                              OR (status = 'running' AND locked_until < now())
                           ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED)
               RETURNING *""",
            (lock_seconds,),
        ).fetchone()


def park(pool: ConnectionPool, run_id: Any, status: str, cost_usd: float, error: str | None = None) -> None:
    with pool.connection() as conn:
        conn.execute(
            "UPDATE runs SET status = %s, cost_usd = %s, error = %s, locked_until = NULL, updated_at = now() WHERE id = %s",
            (status, cost_usd, error, run_id),
        )

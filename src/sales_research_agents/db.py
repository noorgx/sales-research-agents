"""Postgres: connection pool and schema. LangGraph creates its own checkpoint and store tables."""

from __future__ import annotations

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id              uuid PRIMARY KEY,
  idempotency_key text UNIQUE,
  status          text NOT NULL CHECK (status IN ('queued','running','awaiting_review','resume_queued','done','failed')),
  prompt_set      text NOT NULL,
  leads           jsonb NOT NULL CHECK (jsonb_typeof(leads) = 'array'),
  decisions       jsonb,
  cost_usd        numeric(12,6) NOT NULL DEFAULT 0,
  error           text,
  attempts        int NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  locked_until    timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS runs_claim ON runs (status, created_at) WHERE status IN ('queued','resume_queued','running');
CREATE TABLE IF NOT EXISTS sent_emails (
  key        text PRIMARY KEY,
  to_domain  text NOT NULL,
  subject    text NOT NULL,
  sent_at    timestamptz NOT NULL DEFAULT now()
);
"""


def make_pool(dsn: str, size: int = 10) -> ConnectionPool:
    pool = ConnectionPool(dsn, min_size=1, max_size=size, kwargs={"autocommit": True, "row_factory": dict_row}, open=True)
    with pool.connection() as conn:
        conn.execute(SCHEMA)
    return pool

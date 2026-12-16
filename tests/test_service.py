"""API + worker on a real Postgres (compose db, database sra_test), graph on recorded calls.
Skipped when no database is reachable."""

import os
import uuid
from pathlib import Path

import httpx
import psycopg
import pytest

ROOT = Path(__file__).resolve().parent.parent
ADMIN_DSN = os.environ.get("SRA_TEST_ADMIN_DSN", "postgresql://sra:sra_local_only@127.0.0.1:54450/sra")
TEST_DSN = ADMIN_DSN.rsplit("/", 1)[0] + "/sra_test"


def db_available() -> bool:
    try:
        with psycopg.connect(ADMIN_DSN, connect_timeout=2, autocommit=True) as conn:
            if not conn.execute("SELECT 1 FROM pg_database WHERE datname = 'sra_test'").fetchone():
                conn.execute("CREATE DATABASE sra_test")
        return True
    except psycopg.OperationalError:
        return False


pytestmark = pytest.mark.skipif(not db_available(), reason="Postgres not reachable (docker compose up -d db)")


@pytest.fixture(scope="module")
def service():
    env = {
        "DATABASE_URL": TEST_DSN,
        "SRA_LLM": "replay",
        "SRA_MODEL": "qwen3.5:4b",
        "SRA_RECORDINGS": str(ROOT / "evals/recordings/graph.jsonl"),
        "SRA_WEB": "corpus",
        "SMTP_HOST": "127.0.0.1",  # Mailpit from compose
        "SMTP_PORT": "1025",
    }
    with psycopg.connect(TEST_DSN, autocommit=True) as conn:
        # Fresh schema: LangGraph tracks its own migrations in tables that must go too.
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    os.environ.update(env)
    from fastapi.testclient import TestClient

    from sales_research_agents import api

    with TestClient(api.app) as client:
        yield client, api.STATE


LEADS = [
    {"company": "Brightloom", "domain": "brightloom.test"},
    {"company": "Northforge", "domain": "northforge.test"},
    {"company": "Quillflow", "domain": "quillflow.test"},
]


def work(state) -> dict:
    from sales_research_agents import runs, worker

    run = runs.claim(state["pool"])
    assert run is not None
    worker.handle(state["pool"], state["graph"], state["deps"], run)
    return runs.get(state["pool"], str(run["id"]))


def test_full_lifecycle_with_review(service):
    client, state = service
    key = str(uuid.uuid4())
    created = client.post("/api/runs", json={"leads": LEADS, "prompt_set": "v2"}, headers={"Idempotency-Key": key})
    assert created.status_code == 201
    again = client.post("/api/runs", json={"leads": LEADS, "prompt_set": "v2"}, headers={"Idempotency-Key": key})
    assert again.status_code == 200 and again.json()["id"] == created.json()["id"]  # same run, not a second one
    run_id = created.json()["id"]

    assert work(state)["status"] == "awaiting_review"
    detail = client.get(f"/api/runs/{run_id}").json()
    assert detail["waiting_for"] == ["review"]
    drafts = [r for r in detail["results"] if r.get("draft")]
    assert drafts and "score" in detail["cost_by_step"]

    decisions = [{"domain": drafts[0]["lead"]["domain"], "action": "edit", "subject": "Edited subject"}]
    assert client.post(f"/api/runs/{run_id}/review", json={"decisions": decisions}).status_code == 202
    second = client.post(f"/api/runs/{run_id}/review", json={"decisions": decisions})
    assert second.status_code == 409 and second.headers["content-type"].startswith("application/problem+json")

    assert work(state)["status"] == "done"
    with state["pool"].connection() as conn:
        sent = conn.execute("SELECT key, subject FROM sent_emails").fetchall()
    assert sent == [{"key": f"{run_id}:{drafts[0]['lead']['domain']}", "subject": "Edited subject"}]
    query = f'subject:"Edited subject" to:{drafts[0]["lead"]["domain"]}'
    inbox = httpx.get("http://127.0.0.1:8025/api/v1/search", params={"query": query}).json()
    assert inbox["messages_count"] >= 1  # the email really reached the SMTP server


def test_validation_errors_are_problem_details(service):
    client, _ = service
    r = client.post("/api/runs", json={"leads": LEADS, "prompt_set": "v99"})
    assert r.status_code == 422 and r.json()["title"] == "Unknown prompt set"
    assert client.post("/api/runs", json={"leads": [], "prompt_set": "v2"}).status_code == 422


def test_metrics_and_prompt_endpoints(service):
    client, _ = service
    assert "sra_llm_calls_total" in client.get("/metrics").text
    assert "v2" in client.get("/api/prompts").json()["available"]

"""Worker: claims runs, executes the graph until review, resumes after review.
Run several for more throughput; SKIP LOCKED gives each run to one worker."""

from __future__ import annotations

import json
import logging
import signal
import time

from langgraph.types import Command

from . import runs
from .container import app_context
from .observability import AWAITING_REVIEW, RUN_SECONDS, RUNS

log = logging.getLogger("sra.worker")
stopping = False


def handle(pool, graph, deps, run: dict) -> None:
    run_id = str(run["id"])
    cfg = {"configurable": {"thread_id": run_id}}
    started = time.perf_counter()
    try:
        if run["status"] == "resume_queued":
            graph.invoke(Command(resume=run["decisions"]), cfg)
        else:
            graph.invoke({"run_id": run_id, "prompt_set": run["prompt_set"], "leads": run["leads"]}, cfg)
            RUN_SECONDS.observe(time.perf_counter() - started)
        state = graph.get_state(cfg)
        cost = sum(u["usd"] for u in state.values.get("usages", []))
        status = "awaiting_review" if state.next == ("review",) else "done"
        runs.park(pool, run["id"], status, cost)
        RUNS.labels(status).inc()
        log.info(
            json.dumps(
                {
                    "event": "run.parked",
                    "run_id": run_id,
                    "status": status,
                    "cost_usd": round(cost, 4),
                    "seconds": round(time.perf_counter() - started, 1),
                }
            )
        )
    except Exception as e:  # noqa: BLE001 - a failed run is recorded; the worker keeps going
        runs.park(pool, run["id"], "failed", 0, f"{type(e).__name__}: {e}"[:500])
        RUNS.labels("failed").inc()
        log.exception("run failed %s", run_id)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    def stop(*_):
        global stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    with app_context() as (pool, graph, deps):
        log.info(json.dumps({"event": "worker.started"}))
        while not stopping:
            run = runs.claim(pool)
            if run is None:
                with pool.connection() as conn:
                    AWAITING_REVIEW.set(
                        conn.execute("SELECT count(*) AS n FROM runs WHERE status='awaiting_review'").fetchone()["n"]
                    )
                time.sleep(1)
                continue
            handle(pool, graph, deps, run)


if __name__ == "__main__":
    main()

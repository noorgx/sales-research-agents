"""Graph overhead without model latency: an instant stand-in model answers each step from
the corpus ground truth, so the time measured is LangGraph, Postgres checkpoints, memory,
search and fan-out. Model time is measured separately by evals/run_eval.py.

uv run python scripts/bench_graph.py 5      # 5 runs x 40 leads against the compose Postgres
"""

import json
import statistics
import sys
import time
from pathlib import Path

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.store.postgres import PostgresStore
from langgraph.types import Command

from sales_research_agents.costs import Usage
from sales_research_agents.domain import CompanyProfile, Draft, Fact, Person, ResearchNotes, Score
from sales_research_agents.graph import Deps, build_graph
from sales_research_agents.outbox import MemoryOutbox
from sales_research_agents.tools import CorpusWeb

ROOT = Path(__file__).resolve().parent.parent
# Its own database: the stand-in profiles must never reach the app's account memory.
DSN = "postgresql://sra:sra_local_only@127.0.0.1:54450/sra_bench"
TRUTH = {c["name"]: c for c in json.loads((ROOT / "corpus/companies.json").read_text(encoding="utf-8"))}


class TruthLLM:
    model = "truth-stub"

    def structured(self, step, system, user, schema):
        name = next(n for n in TRUTH if n in user) if any(n in user for n in TRUTH) else None
        c = TRUTH.get(name) or next(iter(TRUTH.values()))
        if schema is ResearchNotes:
            obj = ResearchNotes(facts=[Fact(claim=c["signal"]["detail"], url=f"https://{c['domain']}/news.html")])
        elif schema is CompanyProfile:
            obj = CompanyProfile(
                industry=c["industry"],
                employees=c["employees"],
                hq_city=c["hq_city"],
                tech_stack=c["tech_stack"],
                funding_stage=c["funding_stage"],
                signal_type=c["signal"]["type"],
                signal_detail=c["signal"]["detail"],
                pain_point=c["pain_point"],
                decision_maker=Person(**c["decision_maker"]),
            )
        elif schema is Score:
            obj = Score(tier=c["tier"], reasons=["ground truth"])
        else:
            obj = Draft(subject=f"Hello {c['name']}", body=f"Hi {c['decision_maker']['name'].split()[0]}, " + "word " * 80 + "?")
        return obj, Usage(self.model, step, 0, 0)


def main() -> None:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    web = CorpusWeb(ROOT / "corpus")
    leads = [{"company": c["name"], "domain": c["domain"]} for c in TRUTH.values()]
    import psycopg

    with psycopg.connect(DSN.rsplit("/", 1)[0] + "/sra", autocommit=True) as admin:
        if not admin.execute("SELECT 1 FROM pg_database WHERE datname = 'sra_bench'").fetchone():
            admin.execute("CREATE DATABASE sra_bench")
    with PostgresSaver.from_conn_string(DSN) as cp, PostgresStore.from_conn_string(DSN) as store:
        cp.setup()
        store.setup()
        outbox = MemoryOutbox()
        graph = build_graph(Deps(llm=TruthLLM(), search=web, fetch=web, store=store, outbox=outbox), checkpointer=cp)
        timings, resume = [], []
        for i in range(runs):
            run_id = f"bench-{int(time.time())}-{i}"
            cfg = {"configurable": {"thread_id": run_id}}
            t0 = time.perf_counter()
            graph.invoke({"run_id": run_id, "prompt_set": "v2", "leads": leads}, cfg)
            timings.append(time.perf_counter() - t0)
            drafts = [r for r in graph.get_state(cfg).values["results"] if r.get("draft")]
            t1 = time.perf_counter()
            graph.invoke(Command(resume=[{"domain": r["lead"]["domain"], "action": "approve"} for r in drafts]), cfg)
            resume.append(time.perf_counter() - t1)
            per_lead_ms = timings[-1] / len(leads) * 1000
            print(
                f"run {i}: {len(leads)} leads to review in {timings[-1]:.2f} s ({per_lead_ms:.0f} ms per lead), "
                f"review+send {resume[-1] * 1000:.0f} ms, drafts {len(drafts)}"
            )
        first, rest = timings[0], timings[1:] or timings
        print(
            json.dumps(
                {
                    "leads_per_run": len(leads),
                    "first_run_s": round(first, 2),
                    "warm_run_median_s": round(statistics.median(rest), 2),
                    "warm_ms_per_lead": round(statistics.median(rest) / len(leads) * 1000, 1),
                    "resume_and_send_median_ms": round(statistics.median(resume) * 1000, 1),
                    "note": "warm runs reuse account memory (research and enrich skipped)",
                }
            )
        )


if __name__ == "__main__":
    main()

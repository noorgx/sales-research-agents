"""Runs the graph on a few corpus leads with the local model and auto-approves the drafts.
Usage: SRA_LLM=record uv run python scripts/run_local.py 3 v2"""

import csv
import json
import os
import sys
import time
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from sales_research_agents.graph import Deps, build_graph
from sales_research_agents.llm import llm_from_env
from sales_research_agents.outbox import MemoryOutbox
from sales_research_agents.tools import CorpusWeb

n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
prompt_set = sys.argv[2] if len(sys.argv) > 2 else "v2"
web = CorpusWeb(Path("corpus"))
with open("corpus/leads.csv", encoding="utf-8") as f:
    leads = list(csv.DictReader(f))[:n]
outbox = MemoryOutbox()
deps = Deps(llm=llm_from_env(dict(os.environ)), search=web, fetch=web, store=InMemoryStore(), outbox=outbox)
graph = build_graph(deps, checkpointer=InMemorySaver())
cfg = {"configurable": {"thread_id": "local-1"}}
t0 = time.perf_counter()
graph.invoke(
    {
        "run_id": "local-1",
        "prompt_set": prompt_set,
        "leads": [{"company": lead["company"], "domain": lead["domain"]} for lead in leads],
    },
    cfg,
)
state = graph.get_state(cfg)
print(f"researched {n} leads in {time.perf_counter() - t0:.1f} s; waiting at: {state.next}")
for r in state.values["results"]:
    p = r.get("profile") or {}
    print(
        json.dumps(
            {
                "company": r["lead"]["company"],
                "tier": (r.get("score") or {}).get("tier"),
                "employees": p.get("employees"),
                "signal": p.get("signal_type"),
                "issues": r.get("draft_issues"),
                "error": r.get("error"),
            }
        )
    )
drafts = [r for r in state.values["results"] if r.get("draft")]
if drafts:
    print("--- first draft ---\n" + drafts[0]["draft"]["subject"] + "\n" + drafts[0]["draft"]["body"])
graph.invoke(Command(resume=[{"domain": r["lead"]["domain"], "action": "approve"} for r in drafts]), cfg)
print("sent:", list(outbox.sent))
usages = state.values["usages"]
tokens_in = sum(u["input_tokens"] for u in usages)
tokens_out = sum(u["output_tokens"] for u in usages)
print(f"calls: {len(usages)}, tokens in/out: {tokens_in}/{tokens_out}, usd: {sum(u['usd'] for u in usages):.4f}")

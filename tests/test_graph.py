"""The real graph on recorded model calls (evals/recordings), no model or network needed."""

from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from sales_research_agents.graph import Deps, build_graph
from sales_research_agents.llm import ReplayLLM
from sales_research_agents.outbox import MemoryOutbox

ROOT = Path(__file__).resolve().parent.parent
LEADS = [
    {"company": "Brightloom", "domain": "brightloom.test"},
    {"company": "Northforge", "domain": "northforge.test"},
    {"company": "Quillflow", "domain": "quillflow.test"},
]


def make(web, budget=5.0, store=None, outbox=None):
    llm = ReplayLLM(ROOT / "evals/recordings/graph.jsonl", "replay", model="qwen3.5:4b")
    deps = Deps(
        llm=llm, search=web, fetch=web, store=store or InMemoryStore(), outbox=outbox or MemoryOutbox(), budget_usd=budget
    )
    return build_graph(deps, checkpointer=InMemorySaver()), deps


def test_run_waits_for_review_then_sends_only_approved(web):
    outbox = MemoryOutbox()
    graph, _ = make(web, outbox=outbox)
    cfg = {"configurable": {"thread_id": "t1"}}
    graph.invoke({"run_id": "t1", "prompt_set": "v2", "leads": LEADS}, cfg)
    state = graph.get_state(cfg)
    assert state.next == ("review",)
    assert len(state.values["results"]) == 3
    drafts = [r for r in state.values["results"] if r.get("draft")]
    assert drafts and outbox.sent == {}  # nothing goes out before a person decides
    graph.invoke(Command(resume=[{"domain": drafts[0]["lead"]["domain"], "action": "approve"}]), cfg)
    assert list(outbox.sent) == [f"t1:{drafts[0]['lead']['domain']}"]
    assert graph.get_state(cfg).next == ()


def test_rejection_note_becomes_style_memory(web):
    store = InMemoryStore()
    graph, _ = make(web, store=store)
    cfg = {"configurable": {"thread_id": "t2"}}
    graph.invoke({"run_id": "t2", "prompt_set": "v2", "leads": LEADS}, cfg)
    domain = next(r["lead"]["domain"] for r in graph.get_state(cfg).values["results"] if r.get("draft"))
    graph.invoke(Command(resume=[{"domain": domain, "action": "reject", "note": "Do not sign off with a placeholder"}]), cfg)
    assert [i.value["note"] for i in store.search(("style",))] == ["Do not sign off with a placeholder"]


def test_second_run_reuses_account_memory(web):
    store = InMemoryStore()
    graph, _ = make(web, store=store)
    graph.invoke({"run_id": "a", "prompt_set": "v2", "leads": LEADS[:1]}, {"configurable": {"thread_id": "a"}})
    graph.invoke({"run_id": "b", "prompt_set": "v2", "leads": LEADS[:1]}, {"configurable": {"thread_id": "b"}})
    second = graph.get_state({"configurable": {"thread_id": "b"}}).values
    assert second["results"][0]["from_memory"] is True
    steps = {u["step"] for u in second["usages"]}
    assert "research" not in steps and "enrich" not in steps  # memory replaced both calls
    assert "score" in steps


def test_budget_stops_further_calls(web):
    # Recorded local calls cost $0; a negative budget forces the guard to trip on the first call.
    graph, _ = make(web, budget=-1)
    cfg = {"configurable": {"thread_id": "t3"}}
    graph.invoke({"run_id": "t3", "prompt_set": "v2", "leads": LEADS}, cfg)
    results = graph.get_state(cfg).values["results"]
    assert all("budget" in (r["error"] or "") for r in results)
    assert graph.get_state(cfg).values["usages"] == []

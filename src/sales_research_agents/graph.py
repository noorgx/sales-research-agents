"""The LangGraph workflow.

START -> fan out one `lead` branch per lead (Send, run in parallel)
lead:   memory check -> researcher -> analyst (enrich, score) -> writer + critic
review: interrupt() until a person approves, edits or rejects each draft
send:   approved drafts go to the outbox, once per (run, domain)

Durable state lives in the checkpointer (Postgres in the app), so a run survives a
restart and waits at review for as long as the reviewer needs.
"""

from __future__ import annotations

import operator
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.store.base import BaseStore
from langgraph.types import Send, interrupt

from . import agents
from .costs import BudgetExceeded, Ledger, Usage
from .domain import CompanyProfile, Draft, Lead, LeadResult, ResearchNotes, ReviewDecision
from .llm import LLM, LLMError
from .prompts import load as load_prompts
from .tools import Fetcher, Search

MEMORY_MAX_AGE = timedelta(days=30)


def account_ns(domain: str) -> tuple[str, str]:
    """Store namespaces cannot contain dots; domains always do."""
    return ("accounts", domain.lower().replace(".", "_"))


class Outbox(Protocol):
    def send(self, key: str, to_name: str, to_domain: str, subject: str, body: str) -> bool:
        """Returns False when this key was already sent (idempotent)."""


@dataclass
class Deps:
    llm: LLM
    search: Search
    fetch: Fetcher
    store: BaseStore
    outbox: Outbox
    budget_usd: float = 5.0
    ledgers: dict[str, Ledger] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def ledger(self, run_id: str) -> Ledger:
        with self.lock:
            return self.ledgers.setdefault(run_id, Ledger(self.budget_usd))


class RunState(TypedDict, total=False):
    run_id: str
    prompt_set: str
    leads: list[dict[str, str]]
    results: Annotated[list[dict[str, Any]], operator.add]
    usages: Annotated[list[dict[str, Any]], operator.add]
    decisions: list[dict[str, Any]]
    sent: list[str]


class LeadInput(TypedDict):
    run_id: str
    prompt_set: str
    lead: dict[str, str]


def usage_row(u: Usage) -> dict[str, Any]:
    return {
        "model": u.model,
        "step": u.step,
        "input_tokens": u.input_tokens,
        "output_tokens": u.output_tokens,
        "usd": round(u.usd, 6),
        "seconds": round(u.seconds, 3),
    }


def build_graph(deps: Deps, checkpointer: Any = None):
    def fan_out(state: RunState) -> list[Send]:
        return [
            Send("lead", {"run_id": state["run_id"], "prompt_set": state["prompt_set"], "lead": lead}) for lead in state["leads"]
        ]

    def lead_node(inp: LeadInput) -> dict[str, Any]:
        lead = Lead(**inp["lead"])
        prompts = load_prompts(inp["prompt_set"])
        ledger = deps.ledger(inp["run_id"])
        usages: list[Usage] = []
        result = LeadResult(lead=lead)

        def charge(u: Usage) -> None:
            usages.append(u)
            ledger.add(u)

        def guard() -> None:
            if ledger.remaining() <= 0:
                raise BudgetExceeded(f"run budget of ${ledger.budget_usd:.2f} reached")

        try:
            memory = deps.store.get(account_ns(lead.domain), "profile")
            fresh = memory and datetime.fromisoformat(memory.value["at"]) > datetime.now(UTC) - MEMORY_MAX_AGE
            if fresh:
                result.notes = ResearchNotes.model_validate(memory.value["notes"])
                result.profile = CompanyProfile.model_validate(memory.value["profile"])
                result.from_memory = True
            else:
                guard()
                sources = agents.gather_sources(lead, deps.search, deps.fetch)
                result.notes, u = agents.research(lead, sources, deps.llm, prompts)
                charge(u)
                guard()
                result.profile, u = agents.enrich(lead, result.notes, deps.llm, prompts)
                charge(u)
                deps.store.put(
                    account_ns(lead.domain),
                    "profile",
                    {
                        "at": datetime.now(UTC).isoformat(),
                        "domain": lead.domain,
                        "notes": result.notes.model_dump(mode="json"),
                        "profile": result.profile.model_dump(mode="json"),
                        "prompt_set": prompts.version_id,
                    },
                )
            guard()
            result.score, u = agents.score(result.profile, deps.llm, prompts)
            charge(u)
            if result.score.tier in ("A", "B"):
                guard()
                style = [item.value["note"] for item in deps.store.search(("style",), limit=5)]
                result.draft, result.draft_issues, us = agents.write(
                    result.profile, result.score.tier, deps.llm, prompts, style, company=lead.company
                )
                for x in us:
                    charge(x)
        except (LLMError, BudgetExceeded) as e:
            result.error = str(e)
        return {"results": [result.model_dump(mode="json")], "usages": [usage_row(u) for u in usages]}

    def review(state: RunState) -> dict[str, Any]:
        pending = [r for r in state.get("results", []) if r.get("draft")]
        if not pending:
            return {"decisions": []}
        decisions = interrupt(
            {
                "run_id": state["run_id"],
                "drafts": [
                    {
                        "domain": r["lead"]["domain"],
                        "company": r["lead"]["company"],
                        "tier": r["score"]["tier"],
                        "draft": r["draft"],
                        "issues": r["draft_issues"],
                    }
                    for r in pending
                ],
            }
        )
        parsed = [ReviewDecision.model_validate(d) for d in decisions]
        for d in parsed:
            if d.note and d.action in ("edit", "reject"):
                # Style memory: the writer reads these notes on the next drafts.
                deps.store.put(("style",), f"{state['run_id']}:{d.domain}", {"note": d.note, "at": time.time()})
        return {"decisions": [d.model_dump(mode="json") for d in parsed]}

    def send(state: RunState) -> dict[str, Any]:
        by_domain = {r["lead"]["domain"]: r for r in state.get("results", [])}
        sent: list[str] = []
        for d in (ReviewDecision.model_validate(x) for x in state.get("decisions", [])):
            r = by_domain.get(d.domain)
            if d.action == "reject" or not r or not r.get("draft"):
                continue
            draft = Draft.model_validate(r["draft"])
            subject = d.subject if d.action == "edit" and d.subject else draft.subject
            body = d.body if d.action == "edit" and d.body else draft.body
            to = r["profile"]["decision_maker"]["name"]
            deps.outbox.send(f"{state['run_id']}:{d.domain}", to, d.domain, subject, body)
            sent.append(d.domain)
        return {"sent": sent}

    builder = StateGraph(RunState)
    builder.add_node("lead", lead_node)
    builder.add_node("review", review)
    builder.add_node("send", send)
    builder.add_conditional_edges(START, fan_out, ["lead"])
    builder.add_edge("lead", "review")
    builder.add_edge("review", "send")
    builder.add_edge("send", END)
    return builder.compile(checkpointer=checkpointer, store=deps.store)

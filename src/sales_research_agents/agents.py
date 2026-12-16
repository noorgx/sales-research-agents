"""The agents: plain functions over ports (LLM, search, fetch), so they test without LangGraph.

researcher: searches, fetches the company's own pages, extracts facts with sources
analyst:    turns notes into a profile, then scores it against the ideal customer profile
writer:     drafts the email; the critic's checks send it back once if they fail
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from .costs import Usage
from .domain import CompanyProfile, Draft, Lead, ResearchNotes, Score, Source, check_draft
from .llm import LLM
from .prompts import PromptSet
from .tools import Fetcher, Search

PAGE_CHARS = 1800
MAX_PAGES = 4


@dataclass
class StepResult:
    usages: list[Usage] = field(default_factory=list)


def gather_sources(lead: Lead, search: Search, fetch: Fetcher) -> list[Source]:
    """Search a few angles and keep pages on the lead's own domain, most relevant first."""
    queries = [f"{lead.company} about team", f"{lead.company} careers data", f"{lead.company} news", lead.company]
    urls: list[str] = []
    for q in queries:
        for hit in search.search(q, limit=6):
            if lead.domain in hit.url and hit.url not in urls:
                urls.append(hit.url)
    sources: list[Source] = []
    for url in urls[:MAX_PAGES]:
        try:
            sources.append(fetch.fetch(url))
        except Exception:  # noqa: BLE001 - one unreachable page should not stop the research
            continue
    return sources


def research(lead: Lead, sources: list[Source], llm: LLM, prompts: PromptSet) -> tuple[ResearchNotes, Usage]:
    pages = "\n\n".join(f"URL: {s.url}\n{s.text[:PAGE_CHARS]}" for s in sources) or "(no pages found)"
    system, user = prompts.render("research", company=lead.company, domain=lead.domain, pages=pages)
    notes, usage = llm.structured("research", system, user, ResearchNotes)
    # Guardrail: a fact must cite a page we actually fetched.
    fetched = {s.url.rstrip("/") for s in sources}
    notes = ResearchNotes(facts=[f for f in notes.facts if f.url.rstrip("/") in fetched])
    return notes, usage


def enrich(lead: Lead, notes: ResearchNotes, llm: LLM, prompts: PromptSet) -> tuple[CompanyProfile, Usage]:
    facts = "\n".join(f"- {f.claim} ({f.url})" for f in notes.facts) or "(no facts)"
    system, user = prompts.render("enrich", company=lead.company, facts=facts)
    return llm.structured("enrich", system, user, CompanyProfile)


def score(profile: CompanyProfile, llm: LLM, prompts: PromptSet) -> tuple[Score, Usage]:
    system, user = prompts.render("score", profile=profile_text(profile))
    return llm.structured("score", system, user, Score)


def write(
    profile: CompanyProfile,
    tier: str,
    llm: LLM,
    prompts: PromptSet,
    style_notes: list[str],
    max_revisions: int = 1,
    company: str | None = None,
) -> tuple[Draft, list[str], list[Usage]]:
    style = ("Reviewer preferences from earlier drafts:\n" + "\n".join(f"- {n}" for n in style_notes)) if style_notes else ""
    system, user = prompts.render("write", profile=profile_text(profile), tier=tier, style=style)
    usages: list[Usage] = []
    draft, usage = llm.structured("write", system, user, Draft)
    usages.append(usage)
    issues = check_draft(draft, profile, company)
    for _ in range(max_revisions):
        if not issues:
            break
        fix = user + "\n\nYour previous draft:\n" + draft.body + "\n\nFix these problems:\n" + "\n".join(f"- {i}" for i in issues)
        draft, usage = llm.structured("write_revision", system, fix, Draft)
        usages.append(usage)
        issues = check_draft(draft, profile, company)
    return draft, issues, usages


def profile_text(profile: CompanyProfile) -> str:
    return json.dumps(profile.model_dump(mode="json"), ensure_ascii=False, indent=1)

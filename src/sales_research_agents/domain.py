"""Domain models. No framework, database or LLM imports here."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

Tier = Literal["A", "B", "C", "D"]
SignalType = Literal["hiring", "funding", "launch", "expansion", "incident", "none"]


class Lead(BaseModel):
    company: str
    domain: str


class Source(BaseModel):
    url: str
    title: str
    text: str


class Fact(BaseModel):
    """One claim found during research, with the page it came from."""

    claim: str
    url: str


class ResearchNotes(BaseModel):
    facts: list[Fact] = Field(description="Specific, recent facts about the company, each with its source URL")


class Person(BaseModel):
    name: str
    title: str


class CompanyProfile(BaseModel):
    industry: Literal["B2B SaaS", "Fintech", "E-commerce", "Healthcare", "Logistics", "Manufacturing", "Other"]
    employees: int = Field(description="Current headcount; prefer the most recent figure")
    hq_city: str
    tech_stack: list[str] = Field(description="Data tools the company uses, e.g. Snowflake, dbt")
    funding_stage: str
    signal_type: SignalType = Field(description="Most recent buying signal")
    signal_detail: str = Field(description="One sentence describing the signal, from a source page")
    pain_point: str
    decision_maker: Person


class Score(BaseModel):
    tier: Tier
    reasons: list[str] = Field(description="Two to four short reasons tied to the ideal customer profile")


class Draft(BaseModel):
    subject: str = Field(max_length=90)
    body: str = Field(description="Plain text email, 60 to 140 words, one clear call to action")


class LeadResult(BaseModel):
    lead: Lead
    notes: ResearchNotes | None = None
    profile: CompanyProfile | None = None
    score: Score | None = None
    draft: Draft | None = None
    draft_issues: list[str] = []
    error: str | None = None
    from_memory: bool = False


class ReviewDecision(BaseModel):
    domain: str
    action: Literal["approve", "edit", "reject"]
    subject: str | None = None
    body: str | None = None
    note: str | None = Field(default=None, description="Why the reviewer changed or rejected it; kept as style memory")


TITLE_WORDS = {"ceo", "cto", "coo", "cfo", "vp", "head", "director", "chief", "officer", "company", "team", "founder"}
CALL_LENGTHS = {"10", "15", "20", "30"}


def person_name_problem(name: str, company: str | None) -> str | None:
    """A greeting needs a real first name, not the company or a job title."""
    words = name.replace(",", " ").split()
    if len(words) < 2:
        return f"decision maker '{name}' is not a full name"
    if company and words[0].lower() == company.lower():
        return f"decision maker '{name}' is the company name"
    if {w.lower().strip(".") for w in words} & TITLE_WORDS:
        return f"decision maker '{name}' looks like a job title"
    return None


def check_draft(draft: Draft, profile: CompanyProfile, company: str | None = None) -> list[str]:
    """Deterministic guardrails run before a human sees the draft."""
    issues: list[str] = []
    words = len(draft.body.split())
    if words < 60 or words > 140:
        issues.append(f"body has {words} words, expected 60 to 140")
    problem = person_name_problem(profile.decision_maker.name, company)
    if problem:
        issues.append(problem)
    elif profile.decision_maker.name.split()[0].lower() not in draft.body.lower():
        issues.append("does not address the decision maker by first name")
    signal_terms = {w.lower().strip(".,") for w in profile.signal_detail.split() if len(w) > 5}
    if profile.signal_type != "none" and not any(t in draft.body.lower() for t in signal_terms):
        issues.append("does not mention the buying signal")
    if "?" not in draft.body:
        issues.append("no question as a call to action")
    if re.search(r"\[[^\]]*\]|\{[^}]*\}", draft.subject + " " + draft.body):
        issues.append("contains a placeholder like [Your Name]")
    # Every number in the email must come from the current profile (stale or invented figures fail).
    known = (
        {str(profile.employees), f"{profile.employees:,}"} | set(re.findall(r"\d[\d,.]*", profile.signal_detail)) | CALL_LENGTHS
    )
    for number in re.findall(r"\b\d[\d,]*\b", draft.body + " " + draft.subject):
        if number not in known and not (len(number) == 4 and number.startswith("20")):  # years are fine
            issues.append(f"mentions {number}, which is not in the profile")
            break
    for banned in ("leverage", "synergy", "game-changer", "revolutionize", "\u2014"):
        if banned in draft.body.lower():
            issues.append(f"contains '{banned}'")
    return issues

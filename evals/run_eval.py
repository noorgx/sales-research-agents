"""Runs the 200-case eval for one prompt set and one model.

uv run python evals/run_eval.py --prompts v2 --llm ollama --model qwen3.5:4b
uv run python evals/run_eval.py --prompts v2 --llm claude --model claude-opus-5-5   (needs a key; costs money)

Writes evals/results/<prompt version id>__<model>.json with per-case scores, the
score per task and split, tokens, and cost. Local models cost $0 per token; the
report also shows what the same tokens would cost on Claude Opus 5.5, labelled
as an estimate.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean
from threading import Lock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from sales_research_agents import agents, prompts  # noqa: E402
from sales_research_agents.costs import PRICES, Usage  # noqa: E402
from sales_research_agents.domain import CompanyProfile, Lead, ResearchNotes, check_draft  # noqa: E402
from sales_research_agents.llm import ClaudeLLM, LLMError, OllamaLLM, ReplayLLM  # noqa: E402
from sales_research_agents.tools import CorpusWeb  # noqa: E402

TIERS = "ABCD"
NAMES = {c["id"]: c["name"] for c in json.loads((ROOT / "corpus/companies.json").read_text(encoding="utf-8"))}


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def score_enrich(got: CompanyProfile, exp: dict) -> tuple[float, dict]:
    stack_got, stack_exp = {norm(t) for t in got.tech_stack}, {norm(t) for t in exp["tech_stack"]}
    jaccard = len(stack_got & stack_exp) / len(stack_got | stack_exp) if stack_got | stack_exp else 1.0
    fields = {
        "industry": float(got.industry == exp["industry"]),
        "employees": float(abs(got.employees - exp["employees"]) <= 0.1 * exp["employees"]),
        "hq_city": float(norm(got.hq_city) == norm(exp["hq_city"])),
        "tech_stack": jaccard,
        "funding_stage": float(
            norm(exp["funding_stage"]) in norm(got.funding_stage) or norm(got.funding_stage) in norm(exp["funding_stage"])
        ),
        "signal_type": float(got.signal_type == exp["signal_type"]),
        "decision_maker": float(norm(got.decision_maker.name) == norm(exp["decision_maker"]["name"])),
    }
    return mean(fields.values()), fields


def signal_key(signal: dict) -> list[str]:
    """Words a correct note must contain for this signal."""
    d = signal["detail"].lower()
    return {
        "hiring": [w for w in ("head of data", "analytics engineer", "data platform lead", "senior data engineer") if w in d],
        "funding": [re.search(r"\$\d+m", d).group(0)] if re.search(r"\$\d+m", d) else ["raised"],
        "launch": ["launch"],
        "expansion": [d.split("office in ")[-1].strip(".")] if "office in " in d else ["office"],
        "incident": ["outage"],
    }.get(signal["type"], [])


def score_signal(notes: ResearchNotes, exp: dict) -> float:
    text = " ".join(f.claim.lower() for f in notes.facts)
    keys = signal_key(exp)
    return float(bool(keys) and all(k in text for k in keys))


def score_headcount(notes: ResearchNotes, exp: dict) -> float:
    numbers = {int(n) for f in notes.facts for n in re.findall(r"\b(\d{2,5})\b", f.claim.replace(",", ""))}
    return float(exp["employees"] in numbers)


def score_tier(got: str, exp: str) -> float:
    distance = abs(TIERS.index(got) - TIERS.index(exp))
    return 1.0 if distance == 0 else 0.5 if distance == 1 else 0.0


def make_llm(kind: str, model: str, recordings: Path | None):
    if kind == "claude":
        return ClaudeLLM(model=model)
    base = OllamaLLM(model=model, base_url=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11435"))
    if kind == "record":
        return ReplayLLM(recordings, "record", base)
    if kind == "replay":
        return ReplayLLM(recordings, "replay", model=model)
    return base


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompts", default="v2")
    ap.add_argument("--llm", default="ollama", choices=["ollama", "claude", "record", "replay"])
    ap.add_argument("--model", default="qwen3.5:4b")
    ap.add_argument("--split", default="all", choices=["all", "train", "test"])
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    ps = prompts.load(args.prompts)
    recordings = ROOT / f"evals/recordings/eval-{ps.version_id}-{args.model.replace(':', '-')}.jsonl"
    llm = make_llm(args.llm, args.model, recordings)
    web = CorpusWeb(ROOT / "corpus")
    cases = [json.loads(line) for line in (ROOT / "evals/dataset.jsonl").read_text(encoding="utf-8").splitlines()]
    if args.split != "all":
        cases = [c for c in cases if c["split"] == args.split]
    if args.limit:
        keep = sorted({c["company_id"] for c in cases})[: args.limit]
        cases = [c for c in cases if c["company_id"] in keep]

    usages: list[Usage] = []
    lock = Lock()
    notes_cache: dict[str, tuple[ResearchNotes, CompanyProfile] | Exception] = {}

    def charge(u: Usage) -> None:
        with lock:
            usages.append(u)

    def research_company(case: dict) -> tuple[ResearchNotes, CompanyProfile]:
        key = case["company_id"]
        with lock:
            if key in notes_cache:
                hit = notes_cache[key]
                if isinstance(hit, Exception):
                    raise hit
                return hit
        lead = Lead(**case["lead"])
        try:
            sources = agents.gather_sources(lead, web, web)
            notes, u1 = agents.research(lead, sources, llm, ps)
            charge(u1)
            profile, u2 = agents.enrich(lead, notes, llm, ps)
            charge(u2)
            result: tuple[ResearchNotes, CompanyProfile] | Exception = (notes, profile)
        except LLMError as e:
            result = e
        with lock:
            notes_cache[key] = result
        if isinstance(result, Exception):
            raise result
        return result

    def run_case(case: dict) -> dict:
        t0 = time.perf_counter()
        out: dict = {"id": case["id"], "task": case["task"], "split": case["split"]}
        try:
            if case["task"] in ("enrich", "research_signal", "research_headcount"):
                notes, profile = research_company(case)
                if case["task"] == "enrich":
                    out["score"], out["fields"] = score_enrich(profile, case["expected"])
                elif case["task"] == "research_signal":
                    out["score"] = score_signal(notes, case["expected"])
                else:
                    out["score"] = score_headcount(notes, case["expected"])
            elif case["task"] == "score":
                s, u = agents.score(CompanyProfile.model_validate(case["profile"]), llm, ps)
                charge(u)
                out["score"], out["got"], out["expected"] = (
                    score_tier(s.tier, case["expected"]["tier"]),
                    s.tier,
                    case["expected"]["tier"],
                )
            else:
                profile = CompanyProfile.model_validate(case["profile"])
                company = NAMES[case["company_id"]]
                draft, issues, us = agents.write(profile, case["tier"], llm, ps, style_notes=[], max_revisions=0, company=company)
                for u in us:
                    charge(u)
                checks = 8  # kinds of guardrail checks in check_draft
                out["score"], out["issues"] = max(0.0, 1 - len(check_draft(draft, profile, company)) / checks), issues
        except LLMError as e:
            out["score"], out["error"] = 0.0, str(e)[:200]
        out["seconds"] = round(time.perf_counter() - t0, 2)
        return out

    # Research cases first so the shared company research runs once per company.
    order = {"enrich": 0, "research_signal": 1, "research_headcount": 1, "score": 2, "write": 3}
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(run_case, sorted(cases, key=lambda c: order[c["task"]])))
    elapsed = time.perf_counter() - started

    def agg(rows: list[dict]) -> float:
        return round(mean(r["score"] for r in rows), 3) if rows else 0.0

    tasks = sorted({r["task"] for r in results})
    tokens_in, tokens_out = sum(u.input_tokens for u in usages), sum(u.output_tokens for u in usages)
    opus_in, opus_out = PRICES["claude-opus-5-5"]
    report = {
        "prompt_version": ps.version_id,
        "model": args.model,
        "llm": args.llm,
        "cases": len(results),
        "errors": sum(1 for r in results if "error" in r),
        "score": {
            "all": agg(results),
            "train": agg([r for r in results if r["split"] == "train"]),
            "test": agg([r for r in results if r["split"] == "test"]),
        },
        "by_task": {
            t: {
                "all": agg([r for r in results if r["task"] == t]),
                "test": agg([r for r in results if r["task"] == t and r["split"] == "test"]),
            }
            for t in tasks
        },
        "calls": len(usages),
        "tokens": {"input": tokens_in, "output": tokens_out},
        "cost_usd": round(sum(u.usd for u in usages), 4),
        "estimated_cost_on_claude_opus_5_5_usd": round((tokens_in * opus_in + tokens_out * opus_out) / 1_000_000, 4),
        "seconds": round(elapsed, 1),
        "results": results,
    }
    out_dir = ROOT / "evals/results"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{ps.version_id}__{args.model.replace(':', '-')}.json"
    path.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    summary = {k: v for k, v in report.items() if k != "results"}
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

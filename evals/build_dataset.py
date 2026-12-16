"""Builds evals/dataset.jsonl: 200 cases, 5 per corpus company.

task               input                          checks
enrich             lead                           7 profile fields vs ground truth
research_signal    lead (shares the enrich run)   notes mention the latest news
research_headcount lead (shares the enrich run)   notes carry the current, not the stale, headcount
score              ground-truth profile           tier vs the rubric label
write              ground-truth profile + tier    guardrail checks on the email

Split: co-01..co-20 train (prompt tuning), co-21..co-40 test (reported).
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def truth_profile(c: dict) -> dict:
    return {
        "industry": c["industry"],
        "employees": c["employees"],
        "hq_city": c["hq_city"],
        "tech_stack": c["tech_stack"],
        "funding_stage": c["funding_stage"],
        "signal_type": c["signal"]["type"],
        "signal_detail": c["signal"]["detail"],
        "pain_point": c["pain_point"],
        "decision_maker": c["decision_maker"],
    }


def main() -> None:
    companies = json.loads((ROOT / "corpus/companies.json").read_text(encoding="utf-8"))
    rows = []
    for c in companies:
        split = "train" if int(c["id"][-2:]) <= 20 else "test"
        lead = {"company": c["name"], "domain": c["domain"]}
        base = {"company_id": c["id"], "split": split}
        rows.append({**base, "id": f"{c['id']}-enrich", "task": "enrich", "lead": lead, "expected": truth_profile(c)})
        rows.append({**base, "id": f"{c['id']}-signal", "task": "research_signal", "lead": lead, "expected": c["signal"]})
        rows.append(
            {
                **base,
                "id": f"{c['id']}-headcount",
                "task": "research_headcount",
                "lead": lead,
                "expected": {"employees": c["employees"], "stale": max(5, c["employees"] // 3)},
            }
        )
        rows.append(
            {**base, "id": f"{c['id']}-score", "task": "score", "profile": truth_profile(c), "expected": {"tier": c["tier"]}}
        )
        rows.append(
            {**base, "id": f"{c['id']}-write", "task": "write", "profile": truth_profile(c), "tier": c["tier"], "expected": {}}
        )
    out = ROOT / "evals/dataset.jsonl"
    out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(f"{len(rows)} cases -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

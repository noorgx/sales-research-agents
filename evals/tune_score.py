"""Prompt tuning with DSPy: optimizes the lead scoring instructions on the train split
and writes prompt set v3 (other steps taken per step from v1 and v2 by eval results).

uv run --group tune python evals/tune_score.py              # local model through Ollama
uv run --group tune python evals/tune_score.py --claude     # needs a key; costs money

Only train cases (co-01..co-20) are used for tuning. evals/run_eval.py then scores v3 on
the held-out test split like every other prompt version.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import dspy
import yaml

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = ROOT / "src/sales_research_agents/prompts"
TIERS = "ABCD"


class ScoreLead(dspy.Signature):
    """Placeholder; replaced by the v2 scoring instructions before tuning."""

    profile: str = dspy.InputField(desc="Company profile as JSON")
    tier: str = dspy.OutputField(desc="One letter: A, B, C or D")
    reasons: str = dspy.OutputField(desc="Two to four short reasons")


def metric(gold: dspy.Example, pred: dspy.Prediction, trace=None, pred_name=None, pred_trace=None):
    got = (pred.tier or "").strip().upper()[:1]
    if got not in TIERS:
        return dspy.Prediction(score=0.0, feedback=f"tier must be one letter A to D, got {pred.tier!r}")
    distance = abs(TIERS.index(got) - TIERS.index(gold.tier))
    score = 1.0 if distance == 0 else 0.5 if distance == 1 else 0.0
    feedback = "correct" if distance == 0 else f"expected {gold.tier}, got {got}; recount the rubric points for this profile"
    return dspy.Prediction(score=score, feedback=feedback)


def load_cases(split: str) -> list[dspy.Example]:
    rows = [json.loads(line) for line in (ROOT / "evals/dataset.jsonl").read_text(encoding="utf-8").splitlines()]
    return [
        dspy.Example(profile=json.dumps(r["profile"]), tier=r["expected"]["tier"]).with_inputs("profile")
        for r in rows
        if r["task"] == "score" and r["split"] == split
    ]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--claude", action="store_true")
    ap.add_argument("--metric-calls", type=int, default=200)
    args = ap.parse_args()

    if args.claude:
        lm = dspy.LM("anthropic/claude-opus-5-5", max_tokens=4000)
    else:
        lm = dspy.LM(
            "openai/qwen3.5:4b",
            api_base="http://127.0.0.1:11435/v1",
            api_key="ollama-local",
            temperature=0,
            max_tokens=1500,
            # Thinking is on by default on the OpenAI-compatible route; it spent the whole budget
            # thinking and returned empty answers. The native route used elsewhere sends think=false.
            reasoning_effort="none",
        )
    dspy.configure(lm=lm)

    v2 = yaml.safe_load((PROMPTS / "v2.yaml").read_text(encoding="utf-8"))
    seed = ScoreLead.with_instructions(v2["score"]["system"].strip())
    student = dspy.Predict(seed)
    train = load_cases("train")
    # GEPA reads the metric's feedback and proposes better instructions; it needs a val set,
    # so the 20 train companies are split 14/6. Test companies are never seen here.
    optimizer = dspy.GEPA(metric=metric, reflection_lm=lm, max_metric_calls=args.metric_calls, track_stats=True)
    tuned = optimizer.compile(student, trainset=train[:14], valset=train[14:])
    tuned.save(str(ROOT / "evals/results/dspy-score-program.json"), save_program=False)

    instructions = tuned.signature.instructions.strip()
    v1 = yaml.safe_load((PROMPTS / "v1.yaml").read_text(encoding="utf-8"))
    # Per step, the better of v1 and v2 on the TRAIN split (test is never used for choices):
    # v1 research and enrich (v2's longer research prompt lowered news recall), v2 write.
    v3 = {
        "name": "v3",
        "research": v1["research"],
        "enrich": v1["enrich"],
        "score": {"system": instructions + "\n", "user": v2["score"]["user"]},
        "write": v2["write"],
    }
    header = (
        "# v3: research and enrich from v1, write from v2 (better per step on the train split),\n"
        "# scoring instructions optimized by DSPy GEPA on the train split (evals/tune_score.py).\n"
    )
    (PROMPTS / "v3.yaml").write_text(
        header + yaml.safe_dump(v3, sort_keys=False, allow_unicode=False, width=110), encoding="utf-8"
    )
    print("wrote prompts/v3.yaml")
    print(instructions)


if __name__ == "__main__":
    main()

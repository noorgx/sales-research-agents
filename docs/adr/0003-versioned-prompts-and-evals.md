# 0003. Versioned prompts, a 200-case test set, DSPy tuning

Date: 2026-12-16. Status: accepted.

## Decision
- Prompt sets are YAML files (`prompts/v1.yaml`, `v2.yaml`, `v3.yaml`); a version id is the name plus a hash of the file, so every result points at exact text.
- `evals/dataset.jsonl`: 200 cases, 5 per company: profile fields, latest news found, current headcount (not the stale one), lead tier, email checks. Companies 1 to 20 are train, 21 to 40 test.
- Tuning (DSPy GEPA, `evals/tune_score.py`) sees only train cases; every version is reported on the test split.
- promptfoo (`evals/promptfooconfig.yaml`) runs the same cases through a Python provider for a second report with per-version token cost.

## Options compared
- Hand-tuning only: cheap, but no record of why a change helped.
- DSPy MIPROv2: also tunes few-shot examples; more calls on a small model.
- DSPy GEPA: reads the metric's written feedback and proposes new instructions; works with a reflection model and a small train set. Chosen.

## Consequences
- A prompt change that helps one task and hurts another is visible (v2 raised email quality but lowered news recall on qwen3:4b during development).

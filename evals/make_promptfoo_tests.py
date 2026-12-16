"""Writes evals/promptfoo_tests.yaml: the 20 test-split scoring cases."""

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
rows = [json.loads(line) for line in (ROOT / "evals/dataset.jsonl").read_text(encoding="utf-8").splitlines()]
tests = [
    {
        "description": r["id"],
        "vars": {"profile": json.dumps(r["profile"]), "expected": r["expected"]["tier"]},
        "assert": [
            {"type": "equals", "value": r["expected"]["tier"], "metric": "exact tier"},
            {"type": "python", "value": "file://tier_distance.py", "metric": "tier within one"},
        ],
    }
    for r in rows
    if r["task"] == "score" and r["split"] == "test"
]
(ROOT / "evals/promptfoo_tests.yaml").write_text(yaml.safe_dump(tests, sort_keys=False, width=200), encoding="utf-8")
print(f"{len(tests)} promptfoo tests")

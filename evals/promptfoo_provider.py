"""promptfoo provider: runs the real scoring agent for one prompt set.

Replays the model calls recorded by evals/run_eval.py (same prompts, same model), so the
promptfoo report is instant, free and matches run_eval.py. Set PROMPTFOO_LIVE=1 to call
the local model instead.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from sales_research_agents import agents, prompts  # noqa: E402
from sales_research_agents.domain import CompanyProfile  # noqa: E402
from sales_research_agents.llm import LLMError, OllamaLLM, ReplayLLM  # noqa: E402

MODEL = os.environ.get("SRA_MODEL", "qwen3.5:4b")
_llms: dict[str, object] = {}


def llm_for(version_id: str):
    if version_id not in _llms:
        if os.environ.get("PROMPTFOO_LIVE") == "1":
            _llms[version_id] = OllamaLLM(model=MODEL)
        else:
            path = ROOT / f"evals/recordings/eval-{version_id}-{MODEL.replace(':', '-')}.jsonl"
            _llms[version_id] = ReplayLLM(path, "replay", model=MODEL)
    return _llms[version_id]


def call_api(prompt, options, context):
    ps = prompts.load(options["config"]["prompt_set"])
    profile = CompanyProfile.model_validate(json.loads(context["vars"]["profile"]))
    try:
        score, usage = agents.score(profile, llm_for(ps.version_id), ps)
    except LLMError as e:
        return {"error": str(e)}
    return {
        "output": score.tier,
        "tokenUsage": {
            "prompt": usage.input_tokens,
            "completion": usage.output_tokens,
            "total": usage.input_tokens + usage.output_tokens,
        },
        "cost": usage.usd,
        "metadata": {"reasons": score.reasons, "prompt_version": ps.version_id},
    }

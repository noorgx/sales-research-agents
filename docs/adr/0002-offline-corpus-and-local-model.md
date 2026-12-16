# 0002. Offline company corpus and a local model for evals

Date: 2026-12-16. Status: accepted.

## Context
- Evals need known answers. Real company websites change and have no ground truth.
- Claude calls cost money; prompt tuning runs hundreds of calls. Spend needs the owner's yes (README todo).

## Decision
- `corpus/`: 40 invented companies (`.test` domains) with ground truth and small websites. Pages phrase facts differently and include stale facts on purpose (an old headcount in a 2021 news item).
- Search over the corpus is BM25 (`rank-bm25`); fetch reads the same pages. The real web uses SearXNG (self-hosted, one container) or Tavily (key), behind the same ports.
- Evals and tuning run on `qwen3.5:4b` through Ollama on the local GPU, at $0 per token. Reports also show what the same tokens would cost on Claude Opus 5.5, labelled as an estimate.
- The compose file runs its own Ollama service; `OLLAMA_VOLUME` lets a machine reuse model files it already has.

## Consequences
- Numbers in the README are for the local model. Claude numbers come from `run_eval.py --llm claude` once spending is approved.
- A 4B model is weaker than Claude; it makes prompt differences easier to see, which suits prompt tuning.

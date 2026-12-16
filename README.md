# Sales Research Agents: research, score and draft outreach, a person approves every send

Showcase project (not client work). A lead list goes in; agents research each company on the web, build a
profile, score it against an ideal customer profile and draft a first email. Nothing is sent until a person
approves, edits or rejects each draft. Prompts are versioned, scored on a 200-case test set and tuned with DSPy.

LangGraph 1.3 · Claude (Anthropic SDK 2.21, structured output) · local model through Ollama · DSPy 3.5 (GEPA) · promptfoo · Langfuse · PostgreSQL 17 · FastAPI · React 19 + shadcn/ui · SearXNG / Tavily · k6 · Terraform (AWS ECS)

![Review screen](docs/screenshots/03-review.png)

## Results

Measured locally on `qwen3.5:4b` (Ollama, one RTX 5060 Ti), $0 per token. Claude Opus 5.5 is the production
default; its numbers need an API key and a spending yes (todo below).

**Prompt versions on the 100 held-out test cases** (companies 21 to 40; 1.0 is perfect)

| Version | Profile fields | Finds latest news | Current headcount | Lead tier | Email checks | Overall | Tokens | Same tokens on Opus 5.5 |
|---|---|---|---|---|---|---|---|---|
| v1 baseline | 0.80 | 1.00 | 1.00 | 0.65 | 0.78 | 0.846 | 74.6k | $0.91 |
| v2 hand-tuned rules | 0.74 | 0.80 | 0.95 | 0.70 | 0.99 | 0.837 | 88.8k | $0.88 |
| **v3** per-step best + DSPy scorer | 0.80 | 1.00 | 1.00 | 0.70 | 0.99 | **0.899** | 86.3k | $0.89 |

- v2's rules lifted email quality (0.77 to 0.99) and scoring, but its longer research prompt cut news recall (1.00 to 0.80). The eval made the trade visible.
- v3 takes, per step, the better of v1 and v2 on the train split, and DSPy GEPA tunes the scoring instructions on 20 train companies. Test companies are never used for choices.
- Honest reading: the GEPA scorer found a real failure (it counted Dataform as dbt) but ties v2 on test scoring; v3's gain comes from combining steps. Scoring stays the weak step on a 4B model: promptfoo shows exact tier 9, 9 and 8 of 20 for v1, v2, v3, within one tier 17, 19 and 20 of 20, and v3 spends about 30% more tokens on that step (longer instructions).

| What | Number |
|---|---|
| Graph overhead, no model time | 40 leads to review in 0.37 s cold (9 ms per lead), 0.19 s warm with account memory; review and send 20 ms |
| Model time per lead | research 7.5 s, enrich 4.4 s (median, local GPU); the model is the whole bottleneck |
| API under load (k6) | 50 run creates/s + 150 reads/s for 60 s: create p95 **6.9 ms**, read p95 3.1 ms, 0 errors; 600 repeated Idempotency-Keys returned the existing run (2,401 keys, 2,401 runs) |
| Tests | 16 pytest (guardrails, cost and budget, tools, prompts, graph on recorded calls, API and worker lifecycle on Postgres with real SMTP), plus the 200-case eval and the promptfoo comparison |

## Screenshots

A real run on `qwen3.5:4b`, prompts v3, six companies:

| | |
|---|---|
| ![Runs](docs/screenshots/01-runs.png) Start a run, see status and cost | ![Review](docs/screenshots/03-review.png) Drafts with tier, reasons and guardrail flags |
| ![Decisions](docs/screenshots/04-review-decisions.png) Reviewer fixes a wrong fact and rejects a placeholder with a note | ![Done](docs/screenshots/05-run-done.png) After review: sent, rejected, not drafted |
| ![Mailpit](docs/screenshots/06-mailpit.png) Only the two approved emails reached SMTP | ![Evals](docs/screenshots/07-prompt-evals.png) Prompt versions on the test set |

Full review page with sources and cost by step: [docs/screenshots/02-review-full.png](docs/screenshots/02-review-full.png).
In this run the reviewer caught two things the agents got wrong: Harborstack's draft claimed hiring when the company had
launched a portal, and Tidalgrid's subject still read "[Company Name]" (the placeholder check now covers subjects too).

## How it works

![Containers](docs/diagrams/02-containers.png)

- **Agents:** researcher (searches four angles, fetches only the company's own pages, every fact keeps its URL;
  facts citing a page it did not fetch are dropped), analyst (structured profile, then a tier against the rubric),
  writer with a critic (8 checks: length, a real contact name, the news, a question, no placeholders, numbers only
  from the current profile, no hype words, no em dashes; one revision). Tier C and D get no email.
- **Workflow:** LangGraph `Send` fans out one branch per lead, `interrupt()` parks the run at review in the Postgres
  checkpointer, the worker resumes it with the decisions. A run survives restarts while it waits.
- **Memory:** account memory keeps a profile for 30 days, so a second run on the same company skips research and
  enrichment; reviewer notes on edits and rejections are given to the writer on later drafts.
- **Cost:** every model call is charged to its run by step; a run stops calling models at its budget (default $5).
  Langfuse records each call as a generation; Prometheus counts calls, tokens, seconds and dollars per step and model.
- **Sending:** only approved drafts, once per (run, domain), enforced by a primary key.

## Run it

```bash
docker compose --profile llm up -d --wait     # Postgres, Mailpit, Ollama (GPU), API, worker, review screen
docker compose run --rm ollama pull qwen3.5:4b  # first time only, unless OLLAMA_VOLUME points at existing models
open http://localhost:5180                     # review screen;  Mailpit at http://localhost:8025
```

```bash
uv sync && uv run pytest -q                                   # 16 tests (start the db service for the service test)
uv run python evals/run_eval.py --prompts v3 --llm ollama      # 200 cases, score and cost
uv run --group tune python evals/tune_score.py                 # DSPy GEPA on the train split, writes prompts/v3.yaml
PROMPTFOO_PYTHON=.venv/Scripts/python npx promptfoo@0.128.0 eval -c evals/promptfooconfig.yaml
SRA_LLM=claude ANTHROPIC_API_KEY=... docker compose up -d      # Claude Opus 5.5 instead of the local model
```

## Limits

- Evals run on a 4B local model over an invented corpus; real websites are messier. Claude numbers are not in yet.
- The checkout of facts is by URL, not by quote: a fact can cite the right page and still paraphrase it wrongly.
- Not deployed. Terraform (ECS Fargate web, API and worker; RDS; ALB; Secrets Manager) validates.

## Live accounts (todo, needs the owner)

| Needs | Change |
|---|---|
| Anthropic API key and a spending yes | `SRA_LLM=claude`; rerun `run_eval.py --llm claude` for all prompt versions (about $1 per version at Opus 5.5 list prices, from the token counts above) |
| Tavily key (or a hosted SearXNG) for the real web | `SRA_WEB=tavily`, `TAVILY_API_KEY` |
| Langfuse (cloud, or self-hosted v4: 16 GB RAM) | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` |
| AWS account | `terraform apply` in `deploy/terraform` |

## Cost (estimate)

| Item | Monthly |
|---|---|
| ECS Fargate: 2 web+API tasks, 1 worker (0.5 vCPU, 1 GB each) | ~$45 |
| RDS PostgreSQL db.t4g.small, Multi-AZ | ~$55 |
| ALB, NAT gateway, logs, secrets | ~$60 |
| **Infrastructure** | **~$160** |
| Claude Opus 5.5, about 4 calls per lead | ~$0.02 per lead at the token counts above (tier C and D skip the email) |

## Docs

- Diagrams: [docs/diagrams/architecture.drawio](docs/diagrams/architecture.drawio), 9 pages with PNGs.
- ADRs: [docs/adr](docs/adr) (workflow on the Messages API, offline corpus and local model, prompt versions and evals, run queue and review).
- Eval data: `evals/dataset.jsonl`, results per version in `evals/results`, recorded model calls in `evals/recordings`.

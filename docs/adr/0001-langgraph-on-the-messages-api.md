# 0001. LangGraph workflow on the Messages API, not a hosted agent

Date: 2026-12-16. Status: accepted.

## Context
- The job: lead list in, research, enrich, score, draft, a person approves, then send.
- The steps are known in advance; the variation is per lead, not in the plan.
- A person must approve every email, and a run must survive restarts while it waits.

## Options
| Option | For | Against |
|---|---|---|
| LangGraph graph, nodes call the Anthropic SDK | explicit steps, `Send` fan-out per lead, `interrupt()` with a Postgres checkpointer for the approval wait, easy to test | we host the loop |
| Claude Managed Agents | Anthropic hosts the loop and sandbox | the approved stack names LangGraph; a fixed pipeline does not need model-chosen tool calls; approval state would live outside our database |
| One free-form tool-calling agent per lead | flexible | harder to evaluate step by step, more tokens, no stable prompt per step to tune |

## Decision
LangGraph 1.3 (`StateGraph`, `Send`, `interrupt`, `PostgresSaver`, `PostgresStore`) with plain node functions. Model calls go through an LLM port: Claude (Anthropic SDK 2.21, structured output with pydantic, default `claude-opus-5-5`), a local model through Ollama for free tuning runs, and a replay adapter for tests. LangChain is not used; LangGraph does not need it.

## Consequences
- Each step has its own prompt, so prompts are versioned and scored per step (ADR 0003).
- The run waits at review in Postgres for as long as the reviewer needs; the worker resumes it with `Command(resume=decisions)`.
- On resume LangGraph re-runs the review node from its start, so code before `interrupt()` stays side-effect free.

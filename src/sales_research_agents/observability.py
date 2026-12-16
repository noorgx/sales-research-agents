"""Tracing and metrics around the LLM port.

Every model call becomes a Langfuse generation (when LANGFUSE_PUBLIC_KEY is set) and
updates Prometheus counters: calls, tokens, seconds and cost per step and model.
"""

from __future__ import annotations

import os
from typing import TypeVar

from prometheus_client import Counter, Gauge, Histogram
from pydantic import BaseModel

from .costs import Usage
from .llm import LLM, LLMError

T = TypeVar("T", bound=BaseModel)

LLM_CALLS = Counter("sra_llm_calls_total", "Model calls", ["step", "model", "outcome"])
LLM_TOKENS = Counter("sra_llm_tokens_total", "Tokens", ["step", "model", "direction"])
LLM_SECONDS = Histogram("sra_llm_seconds", "Model call duration", ["step", "model"], buckets=(0.5, 1, 2, 5, 10, 20, 40, 80))
LLM_COST = Counter("sra_llm_cost_usd_total", "Model cost in USD", ["step", "model"])
RUNS = Counter("sra_runs_total", "Runs finished by outcome", ["outcome"])
RUN_SECONDS = Histogram("sra_run_seconds", "Run duration until review", buckets=(5, 15, 30, 60, 120, 300, 600, 1200))
AWAITING_REVIEW = Gauge("sra_runs_awaiting_review", "Runs waiting for a person")


class TracedLLM:
    def __init__(self, inner: LLM):
        self.inner = inner
        self.model = inner.model
        self.langfuse = None
        if os.environ.get("LANGFUSE_PUBLIC_KEY"):
            from langfuse import get_client

            self.langfuse = get_client()

    def structured(self, step: str, system: str, user: str, schema: type[T]) -> tuple[T, Usage]:
        if self.langfuse is None:
            return self._call(step, system, user, schema)
        with self.langfuse.start_as_current_observation(
            name=step, as_type="generation", model=self.model, input={"system": system, "user": user}
        ):
            obj, usage = self._call(step, system, user, schema)
            self.langfuse.update_current_generation(
                output=obj.model_dump(mode="json"),
                usage_details={"input": usage.input_tokens, "output": usage.output_tokens},
                cost_details={"total": usage.usd},
            )
            return obj, usage

    def _call(self, step: str, system: str, user: str, schema: type[T]) -> tuple[T, Usage]:
        try:
            obj, usage = self.inner.structured(step, system, user, schema)
        except LLMError:
            LLM_CALLS.labels(step, self.model, "error").inc()
            raise
        LLM_CALLS.labels(step, self.model, "ok").inc()
        LLM_TOKENS.labels(step, self.model, "input").inc(usage.input_tokens)
        LLM_TOKENS.labels(step, self.model, "output").inc(usage.output_tokens)
        LLM_SECONDS.labels(step, self.model).observe(usage.seconds)
        LLM_COST.labels(step, self.model).inc(usage.usd)
        return obj, usage

    def flush(self) -> None:
        if self.langfuse is not None:
            self.langfuse.flush()

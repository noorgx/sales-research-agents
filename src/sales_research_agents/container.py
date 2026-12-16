"""Builds the graph and its dependencies from the environment (12-factor)."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.store.postgres import PostgresStore

from .db import make_pool
from .graph import Deps, build_graph
from .llm import llm_from_env
from .observability import TracedLLM
from .outbox import MemoryOutbox, SmtpOutbox
from .tools import CorpusWeb, HttpFetcher, SearxngSearch, TavilySearch

ROOT = Path(__file__).resolve().parents[2]


def web_from_env(env: dict[str, str]):
    """SRA_WEB: corpus (default, offline) | searxng | tavily."""
    kind = env.get("SRA_WEB", "corpus")
    if kind == "searxng":
        return SearxngSearch(env.get("SEARXNG_URL", "http://127.0.0.1:8888")), HttpFetcher()
    if kind == "tavily":
        return TavilySearch(env["TAVILY_API_KEY"]), HttpFetcher()
    corpus = CorpusWeb(Path(env.get("SRA_CORPUS", ROOT / "corpus")))
    return corpus, corpus


@contextmanager
def app_context(env: dict[str, str] | None = None):
    env = env if env is not None else dict(os.environ)
    dsn = env.get("DATABASE_URL", "postgresql://sra:sra_local_only@127.0.0.1:55450/sra")
    pool = make_pool(dsn)
    with PostgresSaver.from_conn_string(dsn) as checkpointer, PostgresStore.from_conn_string(dsn) as store:
        checkpointer.setup()
        store.setup()
        search, fetch = web_from_env(env)
        outbox = (
            SmtpOutbox(pool, env.get("SMTP_HOST", "127.0.0.1"), int(env.get("SMTP_PORT", "1025")))
            if env.get("SMTP_HOST")
            else MemoryOutbox()
        )
        llm = TracedLLM(llm_from_env(env))
        deps = Deps(
            llm=llm, search=search, fetch=fetch, store=store, outbox=outbox, budget_usd=float(env.get("SRA_RUN_BUDGET_USD", "5"))
        )
        graph = build_graph(deps, checkpointer=checkpointer)
        try:
            yield pool, graph, deps
        finally:
            llm.flush()
            pool.close()

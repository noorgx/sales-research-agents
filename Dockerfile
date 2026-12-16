FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev

FROM python:3.13-slim-bookworm
WORKDIR /app
RUN useradd --create-home --uid 10001 app
COPY --from=build /app/.venv /app/.venv
COPY src ./src
COPY corpus ./corpus
COPY evals/results ./evals/results
COPY evals/recordings ./evals/recordings
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
CMD ["uvicorn", "sales_research_agents.api:app", "--host", "0.0.0.0", "--port", "8000"]

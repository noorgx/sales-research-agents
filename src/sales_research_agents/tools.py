"""Research tools: web search and page fetch, behind small ports.

- CorpusWeb: BM25 search and fetch over corpus/sites (fictional companies, deterministic, offline).
- SearxngSearch + HttpFetcher: the real web through a self-hosted SearXNG and plain HTTP.
- TavilySearch: hosted search API (needs TAVILY_API_KEY; listed as a todo in the README).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx
from rank_bm25 import BM25Okapi

from .domain import Source

TOKEN = re.compile(r"[a-z0-9]+")
TAG = re.compile(r"<[^>]+>")


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


def html_to_text(html: str) -> str:
    """Readable text: trafilatura when it finds main content, a tag strip otherwise."""
    try:
        import trafilatura

        extracted = trafilatura.extract(html, include_comments=False, include_tables=True, favor_recall=True)
        if extracted and len(extracted) > 40:
            return extracted
    except Exception:  # noqa: BLE001 - extraction is best effort; fall back below
        pass
    return re.sub(r"\s+", " ", TAG.sub(" ", html)).strip()


@dataclass
class SearchHit:
    url: str
    title: str
    snippet: str


class Search(Protocol):
    def search(self, query: str, limit: int = 5) -> list[SearchHit]: ...


class Fetcher(Protocol):
    def fetch(self, url: str) -> Source: ...


class CorpusWeb:
    """Search and fetch over the local corpus. URLs look like https://<domain>/<page>."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.pages: list[tuple[str, str, str]] = []  # (url, title, text)
        for site in sorted((self.root / "sites").iterdir()):
            for page in sorted(site.glob("*.html")):
                html = page.read_text(encoding="utf-8")
                title = re.search(r"<title>(.*?)</title>", html)
                path = "" if page.name == "index.html" else page.name
                self.pages.append((f"https://{site.name}/{path}", title.group(1) if title else site.name, html_to_text(html)))
        self.index = BM25Okapi([tokenize(f"{u} {t} {x}") for u, t, x in self.pages])
        self.by_url = {u: (t, x) for u, t, x in self.pages}

    def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        scores = self.index.get_scores(tokenize(query))
        ranked = sorted(range(len(self.pages)), key=lambda i: scores[i], reverse=True)[:limit]
        return [SearchHit(self.pages[i][0], self.pages[i][1], self.pages[i][2][:200]) for i in ranked if scores[i] > 0]

    def fetch(self, url: str) -> Source:
        normalized = url if url.endswith("/") or url.endswith(".html") else url + "/"
        if normalized not in self.by_url:
            raise LookupError(f"not found: {url}")
        title, text = self.by_url[normalized]
        return Source(url=normalized, title=title, text=text)


class SearxngSearch:
    def __init__(self, base_url: str = "http://127.0.0.1:8888", timeout: float = 15.0):
        self.http = httpx.Client(base_url=base_url, timeout=timeout)

    def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        r = self.http.get("/search", params={"q": query, "format": "json"})
        r.raise_for_status()
        return [SearchHit(x["url"], x.get("title", ""), x.get("content", "")) for x in r.json().get("results", [])[:limit]]


class TavilySearch:
    def __init__(self, api_key: str, timeout: float = 20.0):
        self.http = httpx.Client(base_url="https://api.tavily.com", timeout=timeout)
        self.api_key = api_key

    def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        r = self.http.post("/search", json={"api_key": self.api_key, "query": query, "max_results": limit})
        r.raise_for_status()
        return [SearchHit(x["url"], x.get("title", ""), x.get("content", "")) for x in r.json().get("results", [])]


class HttpFetcher:
    """Real web pages. Bounded size and time; identifies itself honestly."""

    def __init__(self, timeout: float = 15.0, max_bytes: int = 2_000_000):
        self.http = httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": "sales-research-agents/0.1"})
        self.max_bytes = max_bytes

    def fetch(self, url: str) -> Source:
        r = self.http.get(url)
        r.raise_for_status()
        html = r.content[: self.max_bytes].decode(r.encoding or "utf-8", errors="replace")
        title = re.search(r"<title>(.*?)</title>", html, re.S)
        return Source(url=str(r.url), title=(title.group(1).strip() if title else url)[:200], text=html_to_text(html)[:20_000])

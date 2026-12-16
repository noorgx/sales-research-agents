from sales_research_agents import prompts
from sales_research_agents.agents import gather_sources
from sales_research_agents.domain import Lead


def test_corpus_search_finds_company_pages(web):
    hits = web.search("Brightloom careers data", limit=3)
    assert hits and all("brightloom.test" in h.url for h in hits)


def test_gather_sources_stays_on_the_lead_domain(web):
    sources = gather_sources(Lead(company="Northforge", domain="northforge.test"), web, web)
    assert 1 <= len(sources) <= 4
    assert all("northforge.test" in s.url for s in sources)


def test_prompt_versions_are_content_hashed():
    v1, v2 = prompts.load("v1"), prompts.load("v2")
    assert v1.version_id.startswith("v1-") and v2.version_id.startswith("v2-")
    system, user = v2.render("score", profile="{}")
    assert "rubric" in system and "{}" in user

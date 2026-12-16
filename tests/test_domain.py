from sales_research_agents.costs import Ledger, Usage
from sales_research_agents.domain import CompanyProfile, Draft, Person, check_draft

PROFILE = CompanyProfile(
    industry="B2B SaaS",
    employees=140,
    hq_city="Leeds",
    tech_stack=["Snowflake", "dbt"],
    funding_stage="Series A",
    signal_type="hiring",
    signal_detail="Acme is hiring a Head of Data",
    pain_point="slow month-end reporting",
    decision_maker=Person(name="Maya Costa", title="VP Data"),
)
GOOD = (
    "Hi Maya, I saw Acme is hiring a Head of Data, which usually means the data team is about to grow fast. "
    "Teams at that stage often find that month-end reporting slows down because pipelines fail quietly and "
    "nobody notices until finance asks why the numbers moved. Pipewatch watches each pipeline and alerts the "
    "owner before a dashboard goes stale, so the new hire starts with a clean picture instead of a backlog. "
    "Would a 15 minute call next week be useful to see whether it fits your setup?"
)


def test_good_draft_passes():
    assert check_draft(Draft(subject="Your new Head of Data", body=GOOD), PROFILE) == []


def test_guardrails_catch_common_failures():
    issues = check_draft(Draft(subject="x", body="Hello there. We leverage AI. [Your Name]"), PROFILE)
    joined = " | ".join(issues)
    for expected in ("words", "first name", "buying signal", "question", "placeholder", "leverage"):
        assert expected in joined


def test_em_dash_is_flagged():
    em_dash = "\u2014"
    assert any(em_dash in i for i in check_draft(Draft(subject="x", body=GOOD.replace(", which", f" {em_dash} which")), PROFILE))


def test_cost_and_budget():
    ledger = Ledger(budget_usd=0.05)
    ledger.add(Usage("claude-opus-5-5", "enrich", input_tokens=2000, output_tokens=500))
    assert round(ledger.usd, 4) == round((2000 * 4 + 500 * 20) / 1_000_000, 4)
    ledger.add(Usage("qwen3:4b", "write", input_tokens=10_000, output_tokens=10_000))
    assert ledger.by_step()["write"]["usd"] == 0  # local model is free per token
    assert ledger.remaining() > 0


def test_company_or_title_as_decision_maker_is_flagged():
    for bad, expected in [
        ("Brightloom, Company", "company name"),
        ("CEO, Chief Executive Officer", "job title"),
        ("Maya", "full name"),
    ]:
        profile = PROFILE.model_copy(update={"decision_maker": Person(name=bad, title="x")})
        assert any(expected in i for i in check_draft(Draft(subject="x", body=GOOD), profile, company="Brightloom")), bad


def test_numbers_must_come_from_the_profile():
    stale = GOOD.replace("which usually means", "after growing to 106 employees, which usually means")
    assert any("106" in i for i in check_draft(Draft(subject="x", body=stale), PROFILE))
    current = GOOD.replace("which usually means", "with 140 people today, which usually means")
    assert check_draft(Draft(subject="Your new Head of Data", body=current), PROFILE) == []


def test_placeholder_in_subject_is_flagged():
    # Found on the review screen: "New Head of Data at [Company Name]"
    issues = check_draft(Draft(subject="New Head of Data at [Company Name]", body=GOOD), PROFILE)
    assert any("placeholder" in i for i in issues)

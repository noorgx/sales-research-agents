"""Generates a corpus of 40 fictional B2B companies: ground truth JSON plus small
static websites under corpus/sites/<domain>/ (home, about, careers, news).

Run: uv run python scripts/generate_corpus.py
All companies, people and domains are invented (.test TLD, RFC 2606).
Pages phrase the same facts differently and include stale facts on purpose,
so extraction has to read carefully (e.g. an old headcount on the news page).
"""

import json
import random
from pathlib import Path

random.seed(20261216)
ROOT = Path(__file__).resolve().parent.parent / "corpus"

PREFIX = [
    "Bright",
    "North",
    "Quill",
    "Harbor",
    "Cinder",
    "Maple",
    "Signal",
    "Ember",
    "Tidal",
    "Granite",
    "Copper",
    "Orbit",
    "Willow",
    "Summit",
    "Lumen",
    "Juniper",
    "Atlas",
    "Beacon",
    "Cobalt",
    "Fern",
]
SUFFIX = ["loom", "stack", "works", "metrics", "flow", "ledger", "grid", "forge", "nest", "path"]
INDUSTRIES = {
    "B2B SaaS": ["subscription analytics", "HR software", "procurement platform", "field service app"],
    "Fintech": ["payments infrastructure", "expense management", "lending platform"],
    "E-commerce": ["online marketplace", "D2C apparel brand", "grocery delivery"],
    "Healthcare": ["clinic scheduling software", "patient engagement platform"],
    "Logistics": ["freight visibility", "last-mile delivery"],
    "Manufacturing": ["industrial sensors", "contract manufacturing"],
}
CITIES = [
    ("Austin", "US"),
    ("Denver", "US"),
    ("Toronto", "CA"),
    ("Leeds", "GB"),
    ("Dublin", "IE"),
    ("Lisbon", "PT"),
    ("Berlin", "DE"),
    ("Amsterdam", "NL"),
    ("Chicago", "US"),
    ("Manchester", "GB"),
]
STACKS = [
    ["Snowflake", "dbt", "Airflow"],
    ["BigQuery", "dbt", "Fivetran"],
    ["Postgres", "Metabase"],
    ["Redshift", "Airflow", "Looker"],
    ["Databricks", "Spark", "dbt"],
    ["MySQL", "Excel"],
    ["Snowflake", "Fivetran", "Looker"],
    ["BigQuery", "Dataform"],
]
FUNDING = ["Bootstrapped", "Seed", "Series A", "Series B", "Series C", "Private equity backed"]
SIGNALS = [
    ("hiring", "is hiring a {role}", ["Head of Data", "Analytics Engineer", "Data Platform Lead", "Senior Data Engineer"]),
    ("funding", "raised a {round} round of {amount}", None),
    (
        "launch",
        "launched {product}",
        ["a self-serve analytics portal", "real-time dashboards for customers", "an API for partners"],
    ),
    ("expansion", "opened a new office in {city}", None),
    ("incident", "apologised for a reporting outage that delayed customer invoices", None),
]
PAINS = [
    "data pipelines break silently",
    "dashboards disagree with finance numbers",
    "slow month-end reporting",
    "no owner for data quality",
    "manual CSV exports between tools",
]
FIRST = [
    "Ana",
    "Ben",
    "Chloe",
    "Dev",
    "Elena",
    "Femi",
    "Grace",
    "Hugo",
    "Ines",
    "Jonah",
    "Kira",
    "Liam",
    "Maya",
    "Nico",
    "Omar",
    "Priya",
]
LAST = [
    "Alvarez",
    "Brennan",
    "Costa",
    "Dubois",
    "Eze",
    "Fischer",
    "Garcia",
    "Haddad",
    "Ivanova",
    "Jensen",
    "Khan",
    "Lopez",
    "Moreau",
    "Novak",
]
TITLES = ["VP Data", "Head of Analytics", "CTO", "Director of Data Engineering", "COO"]


# Ideal customer profile of the fictional seller (Pipewatch: data pipeline monitoring).
def icp_tier(c):
    """Ground-truth tier. A: strong fit and a timely signal; D: poor fit."""
    points = 0
    if c["industry"] in ("B2B SaaS", "Fintech"):
        points += 2
    elif c["industry"] in ("E-commerce", "Logistics"):
        points += 1
    if 50 <= c["employees"] <= 800:
        points += 2
    elif 20 <= c["employees"] < 50 or 800 < c["employees"] <= 2000:
        points += 1
    if any(t in c["tech_stack"] for t in ("Snowflake", "BigQuery", "Databricks", "Redshift")):
        points += 2
    if "dbt" in c["tech_stack"] or "Airflow" in c["tech_stack"]:
        points += 1
    if c["signal"]["type"] in ("hiring", "incident", "funding"):
        points += 2
    elif c["signal"]["type"] == "launch":
        points += 1
    return "A" if points >= 8 else "B" if points >= 6 else "C" if points >= 4 else "D"


def make_company(i):
    name = f"{PREFIX[i % len(PREFIX)]}{SUFFIX[(i * 7 + (i // len(PREFIX)) * 3) % len(SUFFIX)]}"
    industry = random.choice(list(INDUSTRIES))
    sub = random.choice(INDUSTRIES[industry])
    city, country = random.choice(CITIES)
    employees = random.choice([12, 25, 40, 65, 90, 140, 210, 320, 450, 600, 950, 1400, 3200])
    stype, template, options = random.choice(SIGNALS)
    if stype == "hiring":
        detail = template.format(role=random.choice(options))
    elif stype == "funding":
        detail = template.format(
            round=random.choice(["Series A", "Series B", "Series C"]), amount=f"${random.choice([8, 15, 22, 40, 65])}M"
        )
    elif stype == "launch":
        detail = template.format(product=random.choice(options))
    elif stype == "expansion":
        detail = template.format(city=random.choice([c for c, _ in CITIES if c != city]))
    else:
        detail = template
    c = {
        "id": f"co-{i + 1:02d}",
        "name": name,
        "domain": f"{name.lower()}.test",
        "industry": industry,
        "description": sub,
        "employees": employees,
        "hq_city": city,
        "country": country,
        "founded": random.randint(2008, 2022),
        "tech_stack": random.choice(STACKS),
        "funding_stage": random.choice(FUNDING),
        "signal": {"type": stype, "detail": f"{name} {detail}", "month": random.choice(["2026-09", "2026-10", "2026-11"])},
        "pain_point": random.choice(PAINS),
        "decision_maker": {"name": f"{random.choice(FIRST)} {random.choice(LAST)}", "title": random.choice(TITLES)},
    }
    c["tier"] = icp_tier(c)
    return c


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title} | {name}</title></head>
<body><header><a href="/">{name}</a> <nav><a href="/about.html">About</a> <a href="/careers.html">Careers</a> <a href="/news.html">News</a></nav></header>
<main>{body}</main><footer>{name}, {city}. This is a fictional company used for testing.</footer></body></html>"""


def site(c):
    v = int(c["id"][-2:]) % 3  # phrasing variant
    stack = ", ".join(c["tech_stack"])
    home = [
        f"<h1>{c['name']}: {c['description']} for growing teams</h1><p>Trusted by customers across {c['country']}.</p>",
        f"<h1>The {c['description']} teams love</h1><p>{c['name']} helps companies move faster.</p>",
        f"<h1>{c['description'].capitalize()}, done properly</h1><p>Built in {c['hq_city']} since {c['founded']}.</p>",
    ][v]
    about = [
        f"<h1>About us</h1><p>{c['name']} was founded in {c['founded']} and is headquartered in {c['hq_city']}. Today we are a team of {c['employees']} people.</p>"
        f"<p>We are {c['funding_stage'].lower()}.</p><h2>Leadership</h2><p>{c['decision_maker']['name']}, {c['decision_maker']['title']}</p>",
        f"<h1>Our story</h1><p>Started in {c['founded']}. Our {c['employees']} employees work from {c['hq_city']} and remotely.</p>"
        f"<p>Funding: {c['funding_stage']}.</p><p>Meet our {c['decision_maker']['title']}, {c['decision_maker']['name']}.</p>",
        f"<h1>Who we are</h1><p>Headquarters: {c['hq_city']}, {c['country']}. Headcount: about {c['employees']}.</p>"
        f"<p>{c['decision_maker']['name']} leads the team as {c['decision_maker']['title']}. Status: {c['funding_stage']}.</p>",
    ][v]
    careers = (
        f"<h1>Careers</h1><p>Our data team works with {stack}.</p>"
        + (
            f"<h2>Open roles</h2><p>{c['signal']['detail'].replace(c['name'] + ' is hiring a ', '')}</p>"
            if c["signal"]["type"] == "hiring"
            else "<p>No open roles right now.</p>"
        )
        + f"<p>What we want to fix next: {c['pain_point']}.</p>"
    )
    stale = max(5, c["employees"] // 3)
    news = (
        f"<h1>News</h1><article><h2>{c['signal']['month']}</h2><p>{c['signal']['detail']}.</p></article>"
        f"<article><h2>2021-03</h2><p>{c['name']} reached {stale} employees and moved into a new office.</p></article>"
    )
    return {
        "index.html": PAGE.format(title="Home", name=c["name"], city=c["hq_city"], body=home),
        "about.html": PAGE.format(title="About", name=c["name"], city=c["hq_city"], body=about),
        "careers.html": PAGE.format(title="Careers", name=c["name"], city=c["hq_city"], body=careers),
        "news.html": PAGE.format(title="News", name=c["name"], city=c["hq_city"], body=news),
    }


def main():
    companies = [make_company(i) for i in range(40)]
    assert len({c["domain"] for c in companies}) == 40, "domains must be unique"
    (ROOT / "sites").mkdir(parents=True, exist_ok=True)
    for c in companies:
        d = ROOT / "sites" / c["domain"]
        d.mkdir(parents=True, exist_ok=True)
        for name, html in site(c).items():
            (d / name).write_text(html, encoding="utf-8")
    (ROOT / "companies.json").write_text(json.dumps(companies, indent=2) + "\n", encoding="utf-8")
    (ROOT / "leads.csv").write_text(
        "company,domain\n" + "".join(f"{c['name']},{c['domain']}\n" for c in companies), encoding="utf-8"
    )
    tiers = {t: sum(c["tier"] == t for c in companies) for t in "ABCD"}
    print(f"40 companies, tiers {tiers}")


if __name__ == "__main__":
    main()

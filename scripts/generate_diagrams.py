"""Writes docs/diagrams/architecture.drawio (9 pages). Run: python scripts/generate_diagrams.py
Export: draw.io -x -f png -p <page, from 1> -o docs/diagrams/<n>.png docs/diagrams/architecture.drawio
"""

import pathlib
from xml.sax.saxutils import escape

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "diagrams" / "architecture.drawio"

# One color meaning on every page
OURS = "#1971C2"  # built in this repo
EXT = "#E8590C"  # outside systems and people's tools
DATA = "#2B8A3E"  # data stores, queues, caches
INFRA = "#495057"  # hosting, CI, network
RED = "#C92A2A"  # failure path
GREY = "#868E96"
FILL = {OURS: "#E7F5FF", EXT: "#FFF4E6", DATA: "#EBFBEE", INFRA: "#F1F3F5", RED: "#FFF5F5"}

# AWS architecture icon colors (official categories)
AWS_COMPUTE = "#ED7100"
AWS_DB = "#C925D1"
AWS_STORAGE = "#7AA116"
AWS_NET = "#8C4FFF"
AWS_SEC = "#DD344C"
AWS_MGMT = "#E7157B"
AWS_APP = "#E7157B"


class Page:
    def __init__(self, key, name, w=1500, h=900):
        self.key, self.name, self.w, self.h = key, name, w, h
        self.cells, self.n = [], 1

    def id(self):
        self.n += 1
        return f"{self.key}{self.n}"

    def add(self, style, value="", x=0, y=0, w=120, h=60, parent="1", edge=False, src=None, tgt=None, points=None):
        cid = self.id()
        a = f'id="{cid}" value="{escape(value, {chr(34): "&quot;"})}" style="{style}" parent="{parent}"'
        if edge:
            a += ' edge="1"' + (f' source="{src}"' if src else "") + (f' target="{tgt}"' if tgt else "")
            pts = ""
            if points:
                pts = '<Array as="points">' + "".join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in points) + "</Array>"
            geo = f'<mxGeometry relative="1" as="geometry">{pts}</mxGeometry>'
        else:
            a += ' vertex="1"'
            geo = f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/>'
        self.cells.append(f"<mxCell {a}>{geo}</mxCell>")
        return cid

    def title(self, text, sub=""):
        self.add("text;html=1;fontSize=20;fontStyle=1;align=left;verticalAlign=middle;", text, 40, 16, 1000, 32)
        if sub:
            self.add("text;html=1;fontSize=12;fontColor=#495057;align=left;verticalAlign=middle;", sub, 40, 46, 1300, 22)

    def box(self, label, x, y, w, h, color, bold=False, size=12):
        return self.add(
            f"rounded=1;arcSize=8;html=1;whiteSpace=wrap;fillColor={FILL.get(color, '#FFFFFF')};strokeColor={color};"
            f"strokeWidth=1.5;fontSize={size};{'fontStyle=1;' if bold else ''}",
            label,
            x,
            y,
            w,
            h,
        )

    def db(self, label, x, y, w=120, h=74, color=DATA):
        return self.add(
            f"shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=10;html=1;whiteSpace=wrap;fillColor={FILL[color]};"
            f"strokeColor={color};strokeWidth=1.5;fontSize=11;",
            label,
            x,
            y,
            w,
            h,
        )

    def queue(self, label, x, y, w=150, h=48):
        return self.add(
            f"shape=mxgraph.basic.layered_rect;dx=8;html=1;whiteSpace=wrap;fillColor={FILL[DATA]};strokeColor={DATA};"
            "strokeWidth=1.5;fontSize=11;",
            label,
            x,
            y,
            w,
            h,
        )

    def redis(self, label, x, y, size=54):
        # Official Redis logo shape from the draw.io "mscae" / "cisco" set is not stable; use the AWS ElastiCache icon.
        return self.aws("elasticache_for_redis", label, x, y, AWS_DB, size)

    def group(self, label, x, y, w, h, color, dashed=True):
        return self.add(
            f"rounded=1;arcSize=3;html=1;fillColor=none;{'dashed=1;' if dashed else ''}strokeColor={color};strokeWidth=2;"
            f"verticalAlign=top;align=left;spacingLeft=10;spacingTop=4;fontStyle=1;fontColor={color};fontSize=12;",
            label,
            x,
            y,
            w,
            h,
        )

    def aws_group(self, kind, label, x, y, w, h, stroke, dashed=False):
        icons = {
            "cloud": "group_aws_cloud_alt",
            "region": "group_region",
            "vpc": "group_vpc2",
            "public": "group_security_group",
            "private": "group_security_group",
            "az": None,
        }
        icon = icons.get(kind)
        style = (
            f"points=[];outlineConnect=0;html=1;whiteSpace=wrap;fontSize=12;fontStyle=1;container=1;collapsible=0;"
            f"recursiveResize=0;shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.{icon};strokeColor={stroke};fillColor=none;"
            f"verticalAlign=top;align=left;spacingLeft=30;fontColor={stroke};{'dashed=1;' if dashed else 'dashed=0;'}"
            if icon
            else f"rounded=0;html=1;fillColor=none;dashed=1;strokeColor={stroke};verticalAlign=top;align=center;fontColor={stroke};fontSize=12;fontStyle=1;"
        )
        return self.add(style, label, x, y, w, h)

    def aws(self, res, label, x, y, color, size=54):
        return self.add(
            f"sketch=0;outlineConnect=0;fontColor=#232F3E;gradientColor=none;fillColor={color};strokeColor=#ffffff;dashed=0;"
            f"verticalLabelPosition=bottom;verticalAlign=top;align=center;html=1;fontSize=11;fontStyle=0;aspect=fixed;"
            f"shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.{res};labelBackgroundColor=#FFFFFF;",
            label,
            x,
            y,
            size,
            size,
        )

    def person(self, label, x, y):
        return self.add(
            "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;html=1;outlineConnect=0;fontSize=12;"
            "strokeColor=#343A40;fillColor=#FFFFFF;",
            label,
            x,
            y,
            30,
            56,
        )

    def arrow(self, s, t, label="", color=GREY, dashed=False, points=None, both=False):
        return self.add(
            f"edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;strokeColor={color};strokeWidth=1.5;"
            f"fontSize=10;labelBackgroundColor=#FFFFFF;{'dashed=1;' if dashed else ''}{'startArrow=block;startFill=1;' if both else ''}",
            label,
            edge=True,
            src=s,
            tgt=t,
            points=points,
        )

    def line(self, s, t, label=""):
        return self.add(
            f"endArrow=none;html=1;strokeColor={GREY};fontSize=10;labelBackgroundColor=#FFFFFF;", label, edge=True, src=s, tgt=t
        )

    def text(self, label, x, y, w=300, h=24, size=11, bold=False, color="#212529", align="left"):
        return self.add(
            f"text;html=1;whiteSpace=wrap;align={align};verticalAlign=middle;fontSize={size};fontColor={color};"
            f"{'fontStyle=1;' if bold else ''}",
            label,
            x,
            y,
            w,
            h,
        )

    def legend(self, x, y):
        self.text("Legend", x, y, 120, 20, 12, True)
        for i, (c, t) in enumerate(
            [
                (OURS, "Built in this repo"),
                (EXT, "Outside system / user tool"),
                (DATA, "Data store / queue / cache"),
                (INFRA, "Hosting / CI / network"),
                (RED, "Failure path"),
            ]
        ):
            self.add(f"rounded=1;html=1;fillColor={FILL[c]};strokeColor={c};strokeWidth=1.5;", "", x, y + 26 + i * 22, 16, 14)
            self.text(t, x + 24, y + 21 + i * 22, 190, 22, 11)

    def table(self, title, fields, x, y, color=DATA, w=240):
        h = 26 + 16 * len(fields)
        cid = self.add(
            f"swimlane;fontStyle=1;startSize=26;fillColor={FILL.get(color, '#fff')};strokeColor={color};html=1;fontSize=12;",
            title,
            x,
            y,
            w,
            h,
        )
        self.add(
            "text;html=1;align=left;verticalAlign=top;spacingLeft=6;fontSize=10;whiteSpace=wrap;",
            "<br>".join(fields),
            0,
            26,
            w,
            h - 26,
            parent=cid,
        )
        return cid

    def az(self, path, label, x, y, size=50):
        return self.add(
            f"image;aspect=fixed;html=1;points=[];align=center;fontSize=11;image=img/lib/azure2/{path}.svg;"
            "verticalLabelPosition=bottom;verticalAlign=top;labelBackgroundColor=#FFFFFF;",
            label,
            x,
            y,
            size,
            size,
        )

    def phone(self, label, x, y, color=OURS):
        return self.add(
            f"shape=mxgraph.android.phone2;strokeWidth=2;html=1;fillColor={FILL[color]};strokeColor={color};"
            "verticalLabelPosition=bottom;verticalAlign=top;fontSize=11;whiteSpace=wrap;",
            label,
            x,
            y,
            50,
            90,
        )

    def state(self, label, x, y, color=OURS, w=150, h=50):
        return self.add(
            f"rounded=1;arcSize=30;html=1;whiteSpace=wrap;fillColor={FILL[color]};strokeColor={color};fontSize=11;",
            label,
            x,
            y,
            w,
            h,
        )

    def dot(self, x, y):
        return self.add("ellipse;html=1;fillColor=#212529;strokeColor=none;", "", x, y, 20, 20)

    def xml(self):
        edges = [c for c in self.cells if 'edge="1"' in c]
        others = [c for c in self.cells if 'edge="1"' not in c]
        body = '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(edges + others)
        return (
            f'<diagram id="{self.key}" name="{escape(self.name)}"><mxGraphModel dx="{self.w}" dy="{self.h}" grid="1" gridSize="10" '
            f'guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{self.w}" '
            f'pageHeight="{self.h}" math="0" shadow="0"><root>{body}</root></mxGraphModel></diagram>'
        )


pages = []


def msg(p, xs, a, b, label, y, color="#212529"):
    p.add(
        f"endArrow=block;endFill=1;html=1;strokeColor={color};fontSize=10;labelBackgroundColor=#FFFFFF;fontColor={color};",
        label,
        edge=True,
    )
    p.cells[-1] = p.cells[-1].replace(
        '<mxGeometry relative="1" as="geometry"></mxGeometry>',
        f'<mxGeometry relative="1" as="geometry"><mxPoint x="{xs[a]}" y="{y}" as="sourcePoint"/><mxPoint x="{xs[b]}" y="{y}" as="targetPoint"/></mxGeometry>',
    )


def lifelines(p, cols, top=90, gap=270, x0=60, height=780):
    xs = []
    for i, (n, c) in enumerate(cols):
        x = x0 + i * gap
        xs.append(x + 90)
        p.box(f"<b>{n}</b>", x, top, 180, 40, c)
        p.add(f"line;strokeWidth=1;direction=south;html=1;dashed=1;strokeColor={GREY};", "", x + 89, top + 40, 2, height)
    return xs


# ---------- 1. Context ----------
p = Page("ctx", "1 System context", 1450, 720)
p.title("System context (C4 level 1)", "Research agents draft outreach for a sales team; a person approves every email")
rep = p.person("Sales rep (reviewer)", 60, 200)
ops = p.person("Prompt engineer", 60, 480)
app = p.box(
    "<b>Sales research agents</b><br>LangGraph workflow, review screen,<br>prompt versions and evals", 420, 300, 330, 100, OURS
)
claude = p.box("<b>Claude API</b><br>claude-opus-5-5, structured output", 880, 110, 300, 60, EXT)
local = p.box("<b>Local model (Ollama, GPU)</b><br>qwen3.5:4b for tuning and evals", 880, 200, 300, 60, EXT)
web = p.box("<b>Company websites</b><br>SearXNG / Tavily search, HTTP fetch;<br>offline corpus for tests", 880, 300, 300, 70, EXT)
mail = p.box("<b>SMTP</b><br>Mailpit locally, any SMTP in production", 880, 420, 300, 60, EXT)
lf = p.box("<b>Langfuse</b><br>traces, tokens, cost per step", 880, 520, 300, 60, EXT)
p.arrow(rep, app, "1 leads in, review drafts")
p.arrow(ops, app, "tune prompts, read eval reports")
p.arrow(app, claude, "2 HTTPS, per step")
p.arrow(app, local, "2 HTTP (alt)")
p.arrow(app, web, "3 search + fetch")
p.arrow(app, mail, "4 approved emails only")
p.arrow(app, lf, "traces", dashed=True)
p.legend(1230, 520)
pages.append(p)

# ---------- 2. Containers ----------
p = Page("cont", "2 Containers", 1650, 860)
p.title("Containers (C4 level 2)", "The API never runs model work; the worker owns the graph")
p.group("Compose / ECS", 300, 90, 760, 620, OURS)
webui = p.box("<b>Review screen</b><br>React 19, shadcn/ui, nginx :80", 340, 130, 260, 70, OURS)
api = p.box("<b>API</b><br>FastAPI :8000<br>runs, review, prompts, /metrics", 340, 260, 260, 90, OURS)
wk = p.box(
    "<b>Worker</b><br>claims runs (SKIP LOCKED)<br>LangGraph: fan-out per lead,<br>interrupt at review", 680, 240, 300, 110, OURS
)
pg = p.db("<b>PostgreSQL 17</b><br>runs, sent_emails<br>LangGraph checkpoints<br>store: accounts, style", 520, 450, 240, 120)
p.arrow(webui, api, "HTTP /api")
p.arrow(api, pg, "SQL")
p.arrow(wk, pg, "claim, checkpoint, memory")
llm = p.box("<b>LLM port</b><br>Claude | Ollama | Replay", 1120, 160, 220, 60, EXT)
srch = p.box("<b>Search / fetch port</b><br>Corpus BM25 | SearXNG | Tavily", 1120, 270, 260, 60, EXT)
smtp = p.box("<b>SMTP</b> (Mailpit :1025)", 1120, 380, 220, 50, EXT)
lf = p.box("<b>Langfuse</b> generations per step", 1120, 470, 260, 50, EXT)
prom = p.box("<b>Prometheus</b> calls, tokens, cost, seconds", 1120, 560, 280, 50, INFRA)
p.arrow(wk, llm, "structured output", points=[(1040, 290), (1040, 190)])
p.arrow(wk, srch, "", points=[(1060, 300)])
p.arrow(wk, smtp, "approved only", points=[(1040, 310), (1040, 405)])
p.arrow(wk, lf, "", dashed=True, points=[(1020, 320), (1020, 495)])
p.arrow(api, prom, "/metrics", dashed=True, points=[(470, 640), (1260, 640)])
p.legend(60, 640)
pages.append(p)

# ---------- 3. Deployment ----------
p = Page("dep", "3 Deployment", 1600, 860)
p.title(
    "Deployment on AWS (deploy/terraform)", "Private subnets for tasks and database; model and search keys in Secrets Manager"
)
p.aws_group("cloud", "AWS us-east-1", 40, 90, 1180, 740, "#232F3E")
p.aws_group("vpc", "VPC 10.50.0.0/16", 70, 140, 1120, 660, "#8C4FFF")
p.aws_group("public", "Public subnets", 100, 190, 1060, 140, "#7AA116", dashed=True)
p.aws_group("private", "Private subnets", 100, 360, 1060, 220, "#00A4A6", dashed=True)
p.aws_group("private", "Database subnets", 100, 610, 1060, 160, "#C925D1", dashed=True)
alb = p.aws("application_load_balancer", "ALB :443", 300, 230, AWS_NET)
nat = p.aws("nat_gateway", "NAT gateway", 820, 230, AWS_NET)
apit = p.aws("fargate", "api + web tasks", 260, 430, AWS_COMPUTE)
wkt = p.aws("fargate", "worker tasks (1 to 4)", 560, 430, AWS_COMPUTE)
rds = p.aws("rds", "RDS PostgreSQL 17", 460, 660, AWS_DB)
sm = p.aws("secrets_manager", "Secrets Manager\nANTHROPIC_API_KEY, SMTP", 1280, 300, AWS_SEC)
cw = p.aws("cloudwatch", "CloudWatch logs", 1280, 460, AWS_MGMT)
ext = p.box("<b>Claude API, search, SMTP</b>", 1270, 640, 240, 60, EXT)
p.arrow(alb, apit, "HTTP")
p.arrow(apit, rds, "5432")
p.arrow(wkt, rds, "")
p.arrow(wkt, nat, "443 out", points=[(587, 390), (847, 390)])
p.arrow(nat, ext, "", points=[(1390, 255)])
p.arrow(sm, wkt, "task secrets", dashed=True, points=[(1300, 405), (587, 405)])
p.arrow(wkt, cw, "awslogs", dashed=True, points=[(587, 540), (1300, 540)])
pages.append(p)

# ---------- 4. Data flow ----------
p = Page("flow", "4 Data flow", 1650, 700)
p.title("One lead through the agents", "Facts keep their source URL; drafts never leave without a person")
steps = [
    ("Lead<br>company, domain", EXT),
    ("Account memory<br>fresh profile? skip research", DATA),
    ("Researcher<br>search 4 angles, fetch own-domain pages,<br>facts with URLs", OURS),
    ("Analyst<br>profile (structured), tier vs rubric", OURS),
    ("Writer + critic<br>draft, 7 checks, one revision", OURS),
    ("Review<br>approve / edit / reject + note", EXT),
]
prev = None
for i, (label, color) in enumerate(steps):
    x = 40 + i * 265
    b = p.db(label, x, 140, 230, 100) if color == DATA else p.box(label, x, 150, 230, 80, color)
    if prev:
        p.arrow(prev, b, "")
    prev = b
style = p.db("Style memory<br>reviewer notes", 1100, 380, 200, 80)
sent = p.db("sent_emails<br>(run, domain) unique", 1350, 380, 200, 80)
p.arrow(prev, style, "notes on edit / reject", points=[(1430, 320), (1200, 320)])
p.arrow(prev, sent, "approved", points=[(1540, 340), (1450, 340)])
p.text(
    "Guardrails: facts citing a page that was not fetched are dropped; tier C and D get no email; the run stops calling models at its budget.",
    40,
    520,
    1400,
    24,
    11,
    color="#C92A2A",
)
pages.append(p)

# ---------- 5. Sequence ----------
p = Page("seq", "5 Sequence", 1700, 1000)
p.title(
    "Sequence: a run with review, failure and resume",
    "Model errors stop at the lead; a worker crash is recovered from the checkpoint",
)
xs = lifelines(p, [("Rep", EXT), ("API", OURS), ("Postgres", DATA), ("Worker", OURS), ("Model", EXT), ("SMTP", EXT)], height=860)
y = 160
for a, b, label, color in [
    (0, 1, "1 POST /api/runs (Idempotency-Key)", "#212529"),
    (1, 2, "2 insert run, status queued", "#212529"),
    (3, 2, "3 claim SKIP LOCKED", "#212529"),
    (3, 4, "4 per lead: research, enrich, score, write", "#212529"),
    (4, 3, "5 lead 7: invalid JSON (LLMError)", RED),
    (3, 2, "6 lead 7 marked error; others continue", RED),
    (3, 2, "7 checkpoint at review: awaiting_review", "#212529"),
    (0, 1, "8 GET run: drafts, issues, cost by step", "#212529"),
    (0, 1, "9 POST review: approve, edit, reject + note", "#212529"),
    (1, 2, "10 decisions saved, resume_queued", "#212529"),
    (3, 2, "11 claim; worker dies mid-send", RED),
    (3, 2, "12 lock expires; another worker claims", RED),
    (3, 5, "13 send approved (key run:domain)", "#212529"),
    (3, 2, "14 duplicate key: already sent, skip", "#212529"),
    (3, 2, "15 status done", "#212529"),
]:
    msg(p, xs, a, b, label, y, color)
    y += 50
pages.append(p)

# ---------- 6. Use cases ----------
p = Page("uc", "6 Use cases", 1400, 820)
p.title("Use cases", "One column per actor")
rep = p.person("Sales rep", 60, 240)
eng = p.person("Prompt engineer", 60, 600)
p.group("Sales research agents", 260, 90, 860, 700, OURS)
UC = "ellipse;html=1;whiteSpace=wrap;fontSize=11;fillColor=#E7F5FF;strokeColor=#1971C2;"
for i, t in enumerate(
    [
        "Paste a lead list and start a run",
        "See profile, tier and sources per lead",
        "Edit or approve a draft",
        "Reject with a note the writer learns from",
        "See what the run cost per step",
    ]
):
    p.line(rep, p.add(UC, t, 300, 120 + i * 72, 340, 56))
for i, t in enumerate(
    ["Compare prompt versions on the test set", "Tune a step with DSPy on the train split", "Switch the model (Claude, local)"]
):
    p.line(eng, p.add(UC, t, 300, 540 + i * 72, 340, 56))
pages.append(p)

# ---------- 7. Modules ----------
p = Page("mod", "7 Modules", 1600, 820)
p.title("Modules (C4 level 4)", "Agents are plain functions over ports; LangGraph only wires them")
p.table(
    "domain.py",
    ["Lead, Fact, ResearchNotes", "CompanyProfile, Score, Draft", "ReviewDecision", "check_draft(draft, profile)"],
    60,
    110,
    OURS,
    300,
)
p.table(
    "agents.py",
    [
        "gather_sources(lead, search, fetch)",
        "research(...) -> ResearchNotes",
        "enrich(...) -> CompanyProfile",
        "score(...) -> Score",
        "write(...) -> Draft, issues",
    ],
    400,
    110,
    OURS,
    320,
)
p.table(
    "graph.py",
    [
        "build_graph(deps, checkpointer)",
        "fan_out -> Send per lead",
        "lead_node: memory, budget",
        "review: interrupt()",
        "send: idempotent outbox",
    ],
    760,
    110,
    OURS,
    300,
)
p.table(
    "<<port>> LLM",
    ["structured(step, system, user, schema)", "ClaudeLLM | OllamaLLM | ReplayLLM", "TracedLLM (Langfuse, Prometheus)"],
    400,
    340,
    EXT,
    320,
)
p.table("<<port>> Search / Fetcher", ["CorpusWeb (BM25)", "SearxngSearch, TavilySearch", "HttpFetcher"], 760, 340, EXT, 300)
p.table("prompts/", ["v1.yaml, v2.yaml, v3.yaml", "version id = name + sha256[:8]"], 60, 340, DATA, 300)
p.table("runs.py + db.py", ["create (idempotency key)", "claim SKIP LOCKED, park", "submit_review"], 1100, 110, OURS, 280)
p.table(
    "evals/",
    ["build_dataset.py (200 cases)", "run_eval.py (score + cost)", "tune_score.py (DSPy GEPA)", "promptfooconfig.yaml"],
    1100,
    340,
    DATA,
    280,
)
p.table("costs.py", ["Usage(model, step, tokens)", "Ledger(budget_usd)", "PRICES per model"], 60, 540, OURS, 300)
p.legend(1240, 600)
pages.append(p)

# ---------- 8. ERD ----------
p = Page("erd", "8 ERD", 1500, 760)
p.title("Data (PostgreSQL)", "Our tables plus the ones LangGraph manages")
runs_t = p.table(
    "runs",
    [
        "PK id uuid",
        "idempotency_key UNIQUE",
        "status CHECK (6 values)",
        "prompt_set",
        "leads jsonb (array)",
        "decisions jsonb",
        "cost_usd numeric(12,6)",
        "attempts, locked_until",
        "INDEX claim (status, created_at)",
    ],
    60,
    110,
)
sent_t = p.table("sent_emails", ["PK key = run_id:domain", "to_domain, subject", "sent_at"], 60, 400)
cp_t = p.table(
    "checkpoints (LangGraph)", ["thread_id = run id", "checkpoint, metadata", "+ checkpoint_writes, _blobs"], 420, 110, INFRA, 280
)
st_t = p.table(
    "store (LangGraph)",
    ["prefix: accounts.<domain>", "  profile, notes, at, prompt_set", "prefix: style", "  reviewer notes"],
    420,
    330,
    INFRA,
    280,
)
p.arrow(runs_t, cp_t, "1:1 by thread_id")
p.arrow(runs_t, sent_t, "1:n by key prefix")
pages.append(p)

# ---------- 9. State machine ----------
p = Page("sm", "9 State machine", 1500, 600)
p.title("Run lifecycle", "Status column in runs; the graph state lives in the checkpointer")
d0 = p.dot(60, 160)
q = p.state("queued", 140, 145)
r = p.state("running<br>(lock 15 min)", 360, 145)
aw = p.state("awaiting_review", 600, 145, EXT, w=170)
rq = p.state("resume_queued", 860, 145)
dn = p.state("done", 1100, 145, DATA)
fl = p.state("failed", 600, 330, RED)
p.arrow(d0, q, "")
p.arrow(q, r, "claimed")
p.arrow(r, aw, "graph at interrupt")
p.arrow(aw, rq, "review submitted")
p.arrow(rq, dn, "sent")
p.arrow(r, dn, "no drafts (all C/D)", points=[(435, 110), (1175, 110)])
p.arrow(r, fl, "unexpected error", RED)
p.arrow(r, r, "lock expired: reclaimed", dashed=True, points=[(435, 250), (500, 250)])
pages.append(p)

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text('<mxfile host="generate_diagrams.py">' + "".join(pg.xml() for pg in pages) + "</mxfile>\n", encoding="utf-8")
print(f"{OUT}: {len(pages)} pages")

export type Tier = "A" | "B" | "C" | "D";

export interface LeadResult {
  lead: { company: string; domain: string };
  notes?: { facts: { claim: string; url: string }[] } | null;
  profile?: {
    industry: string;
    employees: number;
    hq_city: string;
    tech_stack: string[];
    funding_stage: string;
    signal_type: string;
    signal_detail: string;
    decision_maker: { name: string; title: string };
  } | null;
  score?: { tier: Tier; reasons: string[] } | null;
  draft?: { subject: string; body: string } | null;
  draft_issues: string[];
  error?: string | null;
  from_memory: boolean;
}

export interface Run {
  id: string;
  status: "queued" | "running" | "awaiting_review" | "resume_queued" | "done" | "failed";
  prompt_set: string;
  leads: number | { company: string; domain: string }[];
  cost_usd: string;
  error?: string | null;
  created_at: string;
  results?: LeadResult[];
  sent?: string[];
  cost_by_step?: Record<string, { calls: number; input_tokens: number; output_tokens: number; usd: number; seconds: number }>;
}

export interface Decision {
  domain: string;
  action: "approve" | "edit" | "reject";
  subject?: string;
  body?: string;
  note?: string;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { headers: { "content-type": "application/json" }, ...init });
  if (!res.ok) {
    const problem = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(problem.detail ?? `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  runs: () => call<Run[]>("/api/runs"),
  run: (id: string) => call<Run>(`/api/runs/${id}`),
  create: (leads: { company: string; domain: string }[], prompt_set: string) =>
    call<Run>("/api/runs", {
      method: "POST",
      body: JSON.stringify({ leads, prompt_set }),
      headers: { "content-type": "application/json", "Idempotency-Key": crypto.randomUUID() },
    }),
  review: (id: string, decisions: Decision[]) =>
    call<Run>(`/api/runs/${id}/review`, { method: "POST", body: JSON.stringify({ decisions }) }),
  prompts: () => call<{ available: string[]; evals: Record<string, EvalSummary> }>("/api/prompts"),
};

export interface EvalSummary {
  prompt_version: string;
  model: string;
  score: { all: number; train: number; test: number };
  by_task: Record<string, { all: number; test: number }>;
  tokens: { input: number; output: number };
  cost_usd: number;
  estimated_cost_on_claude_opus_5_5_usd: number;
}

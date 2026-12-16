import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { StatusBadge, TierBadge } from "@/components/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { api, type Decision, type LeadResult, type Run } from "@/lib/api";

type Draftable = LeadResult & { draft: NonNullable<LeadResult["draft"]> };

export function RunPage({ id, onBack }: { id: string; onBack: () => void }) {
  const [run, setRun] = useState<Run | null>(null);
  const [decisions, setDecisions] = useState<Record<string, Decision>>({});

  useEffect(() => {
    const load = () => api.run(id).then(setRun).catch((e) => toast.error(e.message));
    load();
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [id]);

  const drafts = useMemo(() => (run?.results ?? []).filter((r): r is Draftable => Boolean(r.draft)), [run]);
  const others = (run?.results ?? []).filter((r) => !r.draft);
  const reviewing = run?.status === "awaiting_review";

  function decide(domain: string, patch: Partial<Decision>) {
    setDecisions((d) => {
      const base: Decision = d[domain] ?? { domain, action: "approve" };
      return { ...d, [domain]: { ...base, ...patch } };
    });
  }

  async function submit() {
    const list = drafts.map((r) => decisions[r.lead.domain] ?? { domain: r.lead.domain, action: "approve" as const });
    const missingNote = list.find((d) => d.action === "reject" && !d.note?.trim());
    if (missingNote) return toast.error(`Add a note for ${missingNote.domain} so the writer learns from it`);
    try {
      await api.review(id, list);
      toast.success(`${list.filter((d) => d.action !== "reject").length} emails queued to send`);
    } catch (e) {
      toast.error((e as Error).message);
    }
  }

  if (!run) return <p className="text-sm text-muted-foreground">Loading...</p>;
  const steps = Object.entries(run.cost_by_step ?? {});

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="ghost" onClick={onBack}>Back</Button>
        <h2 className="text-xl font-semibold">Run {run.id.slice(0, 8)}</h2>
        <StatusBadge status={run.status} />
        <span className="text-sm text-muted-foreground">prompts {run.prompt_set} · ${Number(run.cost_usd).toFixed(4)}</span>
        {reviewing && drafts.length > 0 && (
          <Button className="ml-auto" onClick={submit}>Submit review ({drafts.length})</Button>
        )}
      </div>

      {run.error && <p className="rounded-md border border-destructive p-3 text-sm text-destructive">{run.error}</p>}
      {(run.status === "queued" || run.status === "running") && (
        <p className="text-sm text-muted-foreground">Agents are researching {run.results?.length ?? 0} done so far...</p>
      )}

      <div className="grid gap-4 xl:grid-cols-2">
        {drafts.map((r) => {
          const d = decisions[r.lead.domain];
          const sent = run.sent?.includes(r.lead.domain);
          return (
            <Card key={r.lead.domain} className={d?.action === "reject" ? "opacity-60" : ""}>
              <CardHeader>
                <div className="flex items-center gap-2">
                  <TierBadge tier={r.score!.tier} />
                  <CardTitle>{r.lead.company}</CardTitle>
                  {r.from_memory && <Badge variant="outline">from memory</Badge>}
                  {sent && <Badge>sent</Badge>}
                </div>
                <CardDescription>
                  {r.profile!.industry} · {r.profile!.employees} people · {r.profile!.hq_city} · {r.profile!.decision_maker.name}, {r.profile!.decision_maker.title}
                </CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3">
                <ul className="list-disc pl-5 text-sm text-muted-foreground">
                  {r.score!.reasons.map((x) => <li key={x}>{x}</li>)}
                </ul>
                <Input
                  aria-label={`Subject for ${r.lead.company}`}
                  disabled={!reviewing}
                  defaultValue={r.draft.subject}
                  onChange={(e) => decide(r.lead.domain, { action: "edit", subject: e.target.value })}
                />
                <Textarea
                  aria-label={`Email to ${r.lead.company}`}
                  rows={9}
                  disabled={!reviewing}
                  defaultValue={r.draft.body}
                  onChange={(e) => decide(r.lead.domain, { action: "edit", body: e.target.value })}
                />
                {r.draft_issues.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {r.draft_issues.map((i) => <Badge key={i} variant="destructive">{i}</Badge>)}
                  </div>
                )}
                {reviewing && (
                  <div className="flex flex-wrap items-center gap-2">
                    <Button size="sm" variant={!d || d.action !== "reject" ? "default" : "outline"} onClick={() => decide(r.lead.domain, { action: d?.body || d?.subject ? "edit" : "approve" })}>
                      Approve
                    </Button>
                    <Button size="sm" variant={d?.action === "reject" ? "destructive" : "outline"} onClick={() => decide(r.lead.domain, { action: "reject" })}>
                      Reject
                    </Button>
                    <Input
                      aria-label={`Note for ${r.lead.company}`}
                      placeholder="Note for the writer (kept as style memory)"
                      className="h-8 flex-1"
                      onChange={(e) => decide(r.lead.domain, { note: e.target.value })}
                    />
                  </div>
                )}
                <details className="text-xs text-muted-foreground">
                  <summary className="cursor-pointer">Sources ({r.notes?.facts.length ?? 0} facts)</summary>
                  <ul className="mt-2 grid gap-1">
                    {r.notes?.facts.map((f) => (
                      <li key={f.claim}>{f.claim} <span className="font-mono">{f.url}</span></li>
                    ))}
                  </ul>
                </details>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {others.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Not drafted</CardTitle>
            <CardDescription>Tier C and D leads get no email; errors stop at the lead, not the run.</CardDescription>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow><TableHead>Company</TableHead><TableHead>Tier</TableHead><TableHead>Why</TableHead></TableRow>
              </TableHeader>
              <TableBody>
                {others.map((r) => (
                  <TableRow key={r.lead.domain}>
                    <TableCell>{r.lead.company}</TableCell>
                    <TableCell>{r.score ? <TierBadge tier={r.score.tier} /> : "-"}</TableCell>
                    <TableCell className="text-sm text-muted-foreground">{r.error ?? r.score?.reasons.join("; ")}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {steps.length > 0 && (
        <Card>
          <CardHeader><CardTitle>Cost by step</CardTitle></CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Step</TableHead><TableHead className="text-right">Calls</TableHead>
                  <TableHead className="text-right">Tokens in / out</TableHead><TableHead className="text-right">Seconds</TableHead>
                  <TableHead className="text-right">USD</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {steps.map(([step, s]) => (
                  <TableRow key={step}>
                    <TableCell>{step}</TableCell>
                    <TableCell className="text-right">{s.calls}</TableCell>
                    <TableCell className="text-right">{s.input_tokens} / {s.output_tokens}</TableCell>
                    <TableCell className="text-right">{s.seconds.toFixed(1)}</TableCell>
                    <TableCell className="text-right">${s.usd.toFixed(4)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

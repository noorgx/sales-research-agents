import { useEffect, useState } from "react";
import { toast } from "sonner";
import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { api, type Run } from "@/lib/api";

const SAMPLE = `Harborstack,harborstack.test
Quillflow,quillflow.test
Signalworks,signalworks.test
Mapleledger,mapleledger.test`;

export function RunsPage({ onOpen }: { onOpen: (id: string) => void }) {
  const [runs, setRuns] = useState<Run[]>([]);
  const [leads, setLeads] = useState(SAMPLE);
  const [promptSet, setPromptSet] = useState("v2");
  const [versions, setVersions] = useState<string[]>(["v2"]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const load = () => api.runs().then(setRuns).catch(() => undefined);
    load();
    api.prompts().then((p) => setVersions(p.available)).catch(() => undefined);
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, []);

  async function start(e: React.FormEvent) {
    e.preventDefault();
    const parsed = leads
      .split("\n")
      .map((line) => line.split(",").map((x) => x.trim()))
      .filter(([company, domain]) => company && domain)
      .map(([company, domain]) => ({ company, domain }));
    if (!parsed.length) return toast.error("Add at least one line: company, domain");
    setBusy(true);
    try {
      const run = await api.create(parsed, promptSet);
      toast.success(`Researching ${parsed.length} companies`);
      onOpen(run.id);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[380px_1fr]">
      <Card>
        <CardHeader>
          <CardTitle>New research run</CardTitle>
          <CardDescription>One company per line: name, domain. Agents research, score and draft; you approve every email.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={start} className="grid gap-3">
            <Textarea aria-label="Leads" rows={8} value={leads} onChange={(e) => setLeads(e.target.value)} className="font-mono text-xs" />
            <label className="grid gap-1 text-sm">
              Prompt version
              <select value={promptSet} onChange={(e) => setPromptSet(e.target.value)} className="h-9 rounded-md border bg-background px-2 text-sm">
                {versions.map((v) => (
                  <option key={v} value={v}>{v}</option>
                ))}
              </select>
            </label>
            <Button type="submit" disabled={busy}>{busy ? "Starting..." : "Start research"}</Button>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Runs</CardTitle>
        </CardHeader>
        <CardContent>
          {runs.length === 0 ? (
            <p className="text-sm text-muted-foreground">No runs yet.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Started</TableHead>
                  <TableHead>Leads</TableHead>
                  <TableHead>Prompts</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Cost</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {runs.map((r) => (
                  <TableRow key={r.id} className="cursor-pointer" onClick={() => onOpen(r.id)}>
                    <TableCell>{new Date(r.created_at).toLocaleString()}</TableCell>
                    <TableCell>{typeof r.leads === "number" ? r.leads : r.leads.length}</TableCell>
                    <TableCell>{r.prompt_set}</TableCell>
                    <TableCell><StatusBadge status={r.status} /></TableCell>
                    <TableCell className="text-right">${Number(r.cost_usd).toFixed(4)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

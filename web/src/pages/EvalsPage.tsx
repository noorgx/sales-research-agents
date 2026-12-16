import { useEffect, useState } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type EvalSummary } from "@/lib/api";

const TASKS = ["enrich", "research_signal", "research_headcount", "score", "write"] as const;
const LABEL: Record<(typeof TASKS)[number], string> = {
  enrich: "Profile fields",
  research_signal: "Finds latest news",
  research_headcount: "Current headcount",
  score: "Lead tier",
  write: "Email checks",
};

export function EvalsPage() {
  const [evals, setEvals] = useState<EvalSummary[]>([]);
  useEffect(() => {
    api.prompts().then((p) => setEvals(Object.values(p.evals).sort((a, b) => a.prompt_version.localeCompare(b.prompt_version))));
  }, []);
  const best = Math.max(...evals.map((e) => e.score.test), 0);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Prompt versions on the test set</CardTitle>
        <CardDescription>200 cases from 40 fictional companies; scores below are the 100 held-out test cases (companies 21 to 40). 1.0 is perfect.</CardDescription>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Version</TableHead>
              <TableHead>Model</TableHead>
              {TASKS.map((t) => <TableHead key={t} className="text-right">{LABEL[t]}</TableHead>)}
              <TableHead className="text-right">Overall</TableHead>
              <TableHead className="text-right">Tokens</TableHead>
              <TableHead className="text-right">Est. on Opus 5.5</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {evals.map((e) => (
              <TableRow key={`${e.prompt_version}-${e.model}`}>
                <TableCell className="font-mono text-xs">{e.prompt_version}</TableCell>
                <TableCell>{e.model}</TableCell>
                {TASKS.map((t) => <TableCell key={t} className="text-right">{e.by_task[t]?.test.toFixed(2) ?? "-"}</TableCell>)}
                <TableCell className={`text-right font-semibold ${e.score.test === best ? "text-emerald-700" : ""}`}>{e.score.test.toFixed(3)}</TableCell>
                <TableCell className="text-right">{(e.tokens.input + e.tokens.output).toLocaleString()}</TableCell>
                <TableCell className="text-right">${e.estimated_cost_on_claude_opus_5_5_usd.toFixed(2)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

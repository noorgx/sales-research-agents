import { useState } from "react";
import { Toaster } from "@/components/ui/sonner";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EvalsPage } from "@/pages/EvalsPage";
import { RunPage } from "@/pages/RunPage";
import { RunsPage } from "@/pages/RunsPage";

export default function App() {
  const [tab, setTab] = useState<"runs" | "evals">("runs");
  const [runId, setRunId] = useState<string | null>(null);
  return (
    <div className="min-h-screen bg-muted/30">
      <header className="border-b bg-background">
        <div className="mx-auto flex max-w-7xl items-center gap-6 px-6 py-3">
          <div>
            <p className="text-sm font-semibold">Pipewatch SDR desk</p>
            <p className="text-xs text-muted-foreground">Research agents draft, people decide</p>
          </div>
          <Tabs value={tab} onValueChange={(v) => { setTab(v as "runs" | "evals"); setRunId(null); }}>
            <TabsList>
              <TabsTrigger value="runs">Runs</TabsTrigger>
              <TabsTrigger value="evals">Prompt evals</TabsTrigger>
            </TabsList>
          </Tabs>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-6 py-6">
        {tab === "evals" ? <EvalsPage /> : runId ? <RunPage id={runId} onBack={() => setRunId(null)} /> : <RunsPage onOpen={setRunId} />}
      </main>
      <Toaster />
    </div>
  );
}

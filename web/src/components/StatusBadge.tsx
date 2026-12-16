import { Badge } from "@/components/ui/badge";
import type { Run, Tier } from "@/lib/api";

const STATUS: Record<Run["status"], { label: string; variant: "default" | "secondary" | "destructive" | "outline" }> = {
  queued: { label: "Queued", variant: "outline" },
  running: { label: "Researching", variant: "secondary" },
  awaiting_review: { label: "Needs review", variant: "default" },
  resume_queued: { label: "Sending", variant: "secondary" },
  done: { label: "Done", variant: "outline" },
  failed: { label: "Failed", variant: "destructive" },
};

export function StatusBadge({ status }: { status: Run["status"] }) {
  const s = STATUS[status];
  return <Badge variant={s.variant}>{s.label}</Badge>;
}

const TIER_STYLE: Record<Tier, string> = {
  A: "bg-emerald-600 text-white",
  B: "bg-sky-600 text-white",
  C: "bg-amber-500 text-white",
  D: "bg-neutral-400 text-white",
};

export function TierBadge({ tier }: { tier: Tier }) {
  return <span className={`inline-flex h-6 w-6 items-center justify-center rounded-md text-xs font-semibold ${TIER_STYLE[tier]}`}>{tier}</span>;
}

"use client";

import { useEffect, useState } from "react";
import { muted } from "@/components/dashboard/ui";
import { loadComplaintImpact } from "./api";
import type { ComplaintImpact, ImpactState } from "./types";

const TONE: Record<ImpactState, string> = {
  investigation_pending: "bg-slate-100 text-[#202631]",
  pending_approval: "bg-slate-100 text-[#202631]",
  dismissed: "bg-emerald-50 text-emerald-800",
  pending_attribution: "bg-amber-50 text-amber-900",
  applied: "bg-red-50 text-[#790017]",
  reversed: "bg-emerald-50 text-emerald-800",
};

// The "Performance Impact" block of a complaint. It appears only when a real person or a ledger event exists, and it
// never predicts a punishment: before a decision it says only that the investigation is pending.
export function ComplaintPerformanceImpact({ complaintId }: { complaintId: number }) {
  const [shown, setShown] = useState<{ id: number; impact: ComplaintImpact | null } | null>(null);
  useEffect(() => {
    let current = true;
    void loadComplaintImpact(complaintId).then((r) => {
      if (current) setShown({ id: complaintId, impact: r.ok ? r.data : null });
    });
    return () => {
      current = false;
    };
  }, [complaintId]);
  const impact = shown?.id === complaintId ? shown.impact : null;
  if (!impact) return null;
  return (
    <section aria-label="Performance Impact" className="flex flex-col gap-2 rounded-[1.1rem] bg-[#F6F7F9] p-4">
      <h3 className="m-0 text-[0.78rem] font-bold uppercase tracking-[0.08em] text-[#790017]">Performance Impact</h3>
      <div className="flex flex-wrap items-center gap-2">
        <span className={`inline-flex rounded-full px-3 py-1 text-[0.78rem] font-bold ${TONE[impact.state]}`}>{impact.label}</span>
        {impact.personName && <span className="text-[0.84rem] font-semibold text-[#202631]">{impact.personName}</span>}
        {impact.state === "applied" && <span className="text-[0.84rem] font-extrabold tabular-nums">−{impact.points} points</span>}
      </div>
      <p className={`${muted} m-0`}>{impact.note}</p>
    </section>
  );
}

"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Card, CardHeading, PillLink, bigNumber, muted } from "@/components/dashboard/ui";
import { loadOverview } from "./api";
import { BAND_LABEL, BAND_STYLE } from "./format";
import type { PerformanceBand, PerformanceOverview } from "./types";

const ORDER: PerformanceBand[] = ["excellent", "good", "satisfactory", "needs_improvement", "critical"];

// A compact summary for the Level 1 dashboard, with the way into the full leaderboard. Read in the browser, so a
// slow or failed read never holds the dashboard back.
export function DashboardPerformanceOverview({ className = "" }: { className?: string }) {
  const [state, setState] = useState<{ overview?: PerformanceOverview; failed?: boolean }>({});
  useEffect(() => {
    let current = true;
    void loadOverview().then((r) => {
      if (current) setState(r.ok ? { overview: r.data } : { failed: true });
    });
    return () => {
      current = false;
    };
  }, []);
  const o = state.overview;
  const total = o ? o.registeredDrivers + o.registeredConductors : 0;
  return (
    <Card className={className}>
      <CardHeading
        title="Performance Overview"
        subtitle="Driver and conductor scores from confirmed complaint outcomes."
        action={<PillLink href="/l1/leaderboard">View Leaderboard</PillLink>}
      />
      {state.failed && <p className={muted}>The performance summary could not be loaded.</p>}
      {!o && !state.failed && <p className={muted}>Loading…</p>}
      {o && (
        <>
          <div className="grid grid-cols-2 gap-3 min-[640px]:grid-cols-4">
            {[
              ["Drivers", o.registeredDrivers],
              ["Conductors", o.registeredConductors],
              ["Confirmed violations", o.confirmedViolations],
              ["Requiring review", o.personnelRequiringReview],
            ].map(([label, value]) => (
              <div key={label as string} className="rounded-[1rem] bg-[#F6F7F9] p-3">
                <p className={`${muted} font-bold`}>{label}</p>
                <p className={`${bigNumber} mt-1 text-[1.7rem] text-[#202631]`}>{value}</p>
              </div>
            ))}
          </div>
          <div aria-label="People by performance level">
            <div className="flex h-2 overflow-hidden rounded-full bg-[#E9ECF0]">
              {ORDER.map((b) => (total ? <div key={b} className={BAND_STYLE[b].bar} style={{ width: `${(o.bands[b] / total) * 100}%` }} /> : null))}
            </div>
            <ul className="m-0 mt-2 flex list-none flex-wrap gap-x-4 gap-y-1 p-0 text-[0.75rem] text-muted">
              {ORDER.map((b) => (
                <li key={b}>{BAND_LABEL[b]}: <strong className="text-[#202631]">{o.bands[b]}</strong></li>
              ))}
            </ul>
          </div>
          {o.needsAttention.length > 0 && (
            <p className={`${muted} m-0`}>
              Lowest scores:{" "}
              {o.needsAttention.slice(0, 3).map((r, i) => (
                <span key={r.personId}>
                  {i > 0 && ", "}
                  <Link href={`/l1/leaderboard/${r.personId}`} className="focus-ring font-bold text-[#A50922] hover:underline">{r.name}</Link> ({r.score})
                </span>
              ))}
            </p>
          )}
        </>
      )}
    </Card>
  );
}

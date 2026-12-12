"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Card, CardHeading, PillLink, bigNumber, muted } from "@/components/dashboard/ui";
import { loadOverview } from "./api";
import type { PerformanceOverview } from "./types";

// A compact entry to the leaderboard for the Level 1 dashboard: one shortcut for each role and the way into the
// full page. Read in the browser, so a slow or failed read never holds the dashboard back.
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
  const shortcuts = [
    { label: "Driver Leaderboard", href: "/l1/leaderboard?role=driver", count: o?.registeredDrivers, unit: "registered drivers" },
    { label: "Conductor Leaderboard", href: "/l1/leaderboard?role=conductor", count: o?.registeredConductors, unit: "registered conductors" },
  ];
  return (
    <Card className={className}>
      <CardHeading
        title="Performance Leaderboard"
        subtitle="Scores from confirmed complaint outcomes. Read-only."
        action={<PillLink href="/l1/leaderboard">View Leaderboard</PillLink>}
      />
      {state.failed && <p className={muted}>The performance summary could not be loaded.</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        {shortcuts.map((s) => (
          <Link key={s.href} href={s.href} className="focus-ring rounded-[1rem] bg-[#F6F7F9] p-3 no-underline hover:bg-[#EFF1F4]">
            <p className="m-0 text-[0.84rem] font-extrabold text-[#A50922]">{s.label}</p>
            <p className={`${bigNumber} m-0 mt-1 text-[1.5rem] text-[#202631]`}>{s.count ?? "–"}</p>
            <p className={`${muted} m-0`}>{s.unit}</p>
          </Link>
        ))}
      </div>
      {o && (
        <p className={`${muted} m-0`}>
          {o.personnelRequiringReview} {o.personnelRequiringReview === 1 ? "person" : "people"} requiring administrative review.
        </p>
      )}
    </Card>
  );
}

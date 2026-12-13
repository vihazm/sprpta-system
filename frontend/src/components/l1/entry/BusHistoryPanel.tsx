"use client";

import { useEffect, useState } from "react";
import { Chip } from "@/components/dashboard/ui";
import { loadBusHistory } from "./api";
import type { BusHistory, HistoryPeriod } from "./types";

const PERIODS: { value: HistoryPeriod; label: string }[] = [
  { value: "7d", label: "Last 7 days" },
  { value: "30d", label: "Last 30 days" },
  { value: "90d", label: "Last 90 days" },
  { value: "12m", label: "Last 12 months" },
  { value: "all", label: "All time" },
];
const RISK_STYLE = {
  low: "bg-green-100 text-green-900",
  moderate: "bg-amber-100 text-amber-900",
  high: "bg-red-100 text-red-900",
} as const;

// What the records say about this bus so far. Confirmed violations (decided by Level 2 or 3) are counted apart from
// complaints, which are only reports. Nothing here is a finding against the bus, the driver or the conductor.
export function BusHistoryPanel({ number }: { number: string }) {
  const [period, setPeriod] = useState<HistoryPeriod>("all");
  const [state, setState] = useState<{ key: string; data: BusHistory | null; failed: boolean } | null>(null);
  const key = `${number}|${period}`;

  useEffect(() => {
    let current = true;
    void loadBusHistory(number, period).then((r) => {
      if (current) setState({ key, data: r.ok ? r.data : null, failed: !r.ok });
    });
    return () => {
      current = false;
    };
  }, [number, period, key]);

  const loaded = state?.key === key ? state : null;
  const h = loaded?.data ?? null;

  return (
    <section aria-label="Bus complaint history" className="flex flex-col gap-3 rounded-[1.25rem] bg-slate-50 px-4 py-3.5 text-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <b className="text-[0.85rem]">Bus complaint history · {number}</b>
        <select
          aria-label="History period"
          className="h-8 rounded-full border border-slate-300 bg-white px-3 text-[0.75rem]"
          value={period}
          onChange={(e) => setPeriod(e.target.value as HistoryPeriod)}
        >
          {PERIODS.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </select>
      </div>
      {!loaded && <p className="m-0 animate-pulse text-[0.78rem]" role="status">Loading the history…</p>}
      {loaded?.failed && <p className="m-0 text-[0.78rem] text-red-800" role="alert">The history could not be loaded. Try again in a moment.</p>}
      {h && !h.found && <p className="m-0 text-[0.78rem]">This bus is not on record, so it has no history here.</p>}
      {h?.found && (
        <>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[0.78rem]">
            <span>Route <b>{h.routeName ?? "not registered"}</b></span>
            <span>District <b>{h.district ?? "not known"}</b></span>
            {h.risk && (
              <span className="inline-flex items-center gap-2">
                Risk overview
                <span className={`rounded-full px-3 py-0.5 text-[0.75rem] font-extrabold uppercase ${RISK_STYLE[h.risk.level]}`}>{h.risk.level}</span>
              </span>
            )}
          </div>
          {h.total === 0 ? (
            <p className="m-0 text-[0.78rem]">No complaints registered about this bus in this period.</p>
          ) : (
            <dl className="m-0 grid grid-cols-2 gap-2 text-[0.78rem] sm:grid-cols-4">
              {[
                ["Total complaints", h.total],
                ["Pending", h.pending],
                ["Under investigation", h.underInvestigation],
                ["Resolved", h.resolved],
                ["Confirmed violations", h.confirmedViolations],
                ["Not confirmed", h.unverified],
                ["Rejected", h.rejected],
                ["Latest complaint", h.latestComplaint ?? "not recorded"],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-xl bg-white px-3 py-2">
                  <dt className="text-[0.68rem] uppercase tracking-wide text-slate-600">{label}</dt>
                  <dd className="m-0 text-[1rem] font-extrabold">{value}</dd>
                </div>
              ))}
            </dl>
          )}
          {h.topCategory && <p className="m-0 text-[0.78rem]">Most reported: <b>{h.topCategory}</b></p>}
          {h.repeats.length > 0 && (
            <p className="m-0 flex flex-wrap items-center gap-2 text-[0.78rem]">
              <Chip tone="warn">Repeat complaints</Chip>
              {h.repeats.map((r) => `${r.category}: ${r.count} in ${r.days} days`).join(" · ")}
            </p>
          )}
          {h.risk && (
            <p className="m-0 text-[0.75rem]">
              {h.risk.basis.join("; ")}. {h.risk.note}
            </p>
          )}
          {h.people.length > 0 && (
            <p className="m-0 text-[0.75rem]">
              Confirmed through a Level 2 decision on this bus:{" "}
              {h.people.map((p) => `${p.name} (${p.role}, score ${p.score})`).join(", ")}.
            </p>
          )}
        </>
      )}
    </section>
  );
}

"use client";

import Link from "next/link";
import { Card, Chip, PillLink, muted } from "@/components/dashboard/ui";
import { STATUS_TONE, ageText } from "@/components/l1/status";
import { DashboardPerformanceOverview } from "@/components/l1/performance/DashboardPerformanceOverview";
import type { ComplaintRow, Analytics } from "./api";
import { ComplaintAnalytics } from "./ComplaintAnalytics";
import { DeadlineAlertsCard } from "./DeadlineAlertsCard";
import { useDashboard } from "./DashboardData";
import type { DashboardOverview } from "./types";

const th = "px-3 py-2 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";

export type DashboardInitial = { overview?: DashboardOverview; analytics?: Analytics; recent?: ComplaintRow[] };

function SummaryCard({ title, value, href, note }: { title: string; value: number | undefined; href: string; note: string }) {
  return (
    <Link
      href={href}
      className="focus-ring flex flex-col gap-1 rounded-[0.9rem] border border-[#E5E7EB] bg-white p-4 transition-colors hover:border-crimson"
    >
      <span className="text-[0.8rem] font-bold text-muted">{title}</span>
      <span className="font-display text-[2rem] font-extrabold leading-none tabular-nums text-ink">{value ?? "–"}</span>
      <span className="text-[0.75rem] text-muted">{note}</span>
    </Link>
  );
}

// The Level 1 landing page (UC-L1-12): what is waiting, then what was entered lately. Every figure is read from the
// backend. The full analytics stay available under "More figures".
export function DashboardView({ name, initial }: { name: string; initial: DashboardInitial }) {
  const { data, error, refresh } = useDashboard();
  const waiting = data?.waiting ?? [];
  const portal = data?.portal ?? [];
  const nothing = data !== null && waiting.length === 0 && portal.length === 0;

  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="m-0 text-[1.4rem] font-extrabold tracking-[-0.02em] text-ink">Dashboard</h1>
          <p className="m-0 mt-0.5 text-[0.84rem] text-muted">Welcome, {name}.</p>
        </div>
        <PillLink primary href="/l1/new-complaint">New Complaint</PillLink>
      </header>

      {error && !data && (
        <p role="alert" className="m-0 rounded-[0.9rem] bg-red-50 px-4 py-3 text-[0.84rem] font-semibold text-red-800">
          The numbers could not be loaded. {error}{" "}
          <button type="button" onClick={refresh} className="focus-ring cursor-pointer font-extrabold underline">Try again</button>
        </p>
      )}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard title="Draft Complaints" value={data?.queues.drafts} href="/l1/complaints?status=draft&scope=all" note="Started, not yet registered" />
        <SummaryCard title="Incomplete Cases" value={data?.queues.incomplete} href="/l1/complaints?status=incomplete&scope=all" note="Information missing" />
        <SummaryCard title="Pending Portal Submissions" value={data?.queues.portal} href="/l1/portal-submissions" note="Waiting for your check" />
        <SummaryCard title="Forwarded Complaints" value={initial.overview?.forwardedTotal} href="/l1/complaints?status=forwarded" note="Forwarded this month" />
      </div>

      <DeadlineAlertsCard />

      <DashboardPerformanceOverview />

      <Card>
        <div className="flex items-center justify-between gap-2">
          <h2 className="m-0 text-[1rem] font-extrabold text-ink">Needs attention</h2>
        </div>
        {nothing && <p className={muted}>Nothing is waiting. Every case has moved on.</p>}
        {(waiting.length > 0 || portal.length > 0) && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[34rem] border-collapse text-[0.84rem]">
              <thead>
                <tr>
                  <th className={th}>Reference</th>
                  <th className={th}>Subject</th>
                  <th className={th}>Status</th>
                  <th className={th}>Waiting</th>
                  <th className={th}><span className="sr-only">Action</span></th>
                </tr>
              </thead>
              <tbody>
                {portal.slice(0, 4).map((p) => (
                  <tr key={`p${p.id}`} className="border-t border-[#EEF0F3]">
                    <td className="px-3 py-2 text-muted">Portal</td>
                    <td className="max-w-[22rem] truncate px-3 py-2 font-semibold">{p.title}</td>
                    <td className="px-3 py-2"><Chip tone="brand">Awaiting your check</Chip></td>
                    <td className="px-3 py-2 text-muted">{ageText(p.ageMinutes)}</td>
                    <td className="px-3 py-2 text-right"><PillLink href="/l1/portal-submissions">Review</PillLink></td>
                  </tr>
                ))}
                {waiting.slice(0, 6).map((w) => (
                  <tr key={`w${w.id}`} className="border-t border-[#EEF0F3]">
                    <td className="px-3 py-2 font-bold text-crimson-hover">{w.reference ?? "Draft"}</td>
                    <td className="max-w-[22rem] truncate px-3 py-2 font-semibold">{w.title}</td>
                    <td className="px-3 py-2"><Chip tone={STATUS_TONE[w.status]}>{w.status}</Chip></td>
                    <td className="px-3 py-2 text-muted">{ageText(w.ageMinutes)}</td>
                    <td className="px-3 py-2 text-right"><PillLink href={`/l1/new-complaint?id=${w.id}`}>Continue</PillLink></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card>
        <div className="flex items-center justify-between gap-2">
          <h2 className="m-0 text-[1rem] font-extrabold text-ink">Recent complaints</h2>
          <Link href="/l1/complaints" className="focus-ring text-[0.8rem] font-bold text-crimson-hover hover:underline">View All Complaints</Link>
        </div>
        {(initial.recent ?? []).length === 0 ? (
          <p className={muted}>You have not entered any complaints yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[34rem] border-collapse text-[0.84rem]">
              <thead>
                <tr>
                  <th className={th}>Reference</th>
                  <th className={th}>Subject</th>
                  <th className={th}>Received</th>
                  <th className={th}>Status</th>
                  <th className={th}><span className="sr-only">Action</span></th>
                </tr>
              </thead>
              <tbody>
                {(initial.recent ?? []).map((c) => (
                  <tr key={c.id} className="border-t border-[#EEF0F3]">
                    <td className="px-3 py-2 font-bold text-crimson-hover">{c.reference ?? "Draft"}</td>
                    <td className="max-w-[22rem] truncate px-3 py-2 font-semibold">{c.subject ?? "No subject"}</td>
                    <td className="px-3 py-2 text-muted">{c.date ?? "–"}</td>
                    <td className="px-3 py-2"><Chip tone={STATUS_TONE[c.status] ?? "info"}>{c.status}</Chip></td>
                    <td className="px-3 py-2 text-right"><PillLink href={`/l1/complaints/${c.id}`}>View Details</PillLink></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <details className="rounded-[0.9rem] border border-[#E5E7EB] bg-white p-4">
        <summary className="cursor-pointer text-[0.88rem] font-extrabold text-ink">More figures</summary>
        <div className="mt-3">
          <ComplaintAnalytics initial={initial.analytics} />
        </div>
      </details>
    </div>
  );
}

"use client";

import Link from "next/link";
import { Icon } from "@/components/dashboard/icons";
import { Card, CardHeading, PillLink, bigNumber, muted } from "@/components/dashboard/ui";
import { loadHistory, loadPersonComplaints } from "./api";
import { ROLE_LABEL, complaintHref, day, when } from "./format";
import { PerformanceBandBadge } from "./PerformanceBandBadge";
import { PerformanceEventTimeline } from "./PerformanceEventTimeline";
import { PerformanceHistoryChart } from "./PerformanceHistoryChart";
import { PerformancePolicyExplanation } from "./PerformancePolicyExplanation";
import { PerformanceScoreBar } from "./PerformanceScoreBar";
import type { PersonPerformance } from "./types";
import { usePaged } from "./usePaged";

const STAGE = { pending: "Pending", confirmed: "Confirmed", dismissed: "Dismissed" } as const;

// One driver's or conductor's performance. Read-only and reused by the leaderboard page and the directories:
// `embedded` drops the back link. It never shows a Level 2 decision's reasoning or notes.
export function PersonnelPerformanceDetails({ person: p, embedded = false }: { person: PersonPerformance; embedded?: boolean }) {
  const history = usePaged(loadHistory, p.personId);
  const complaints = usePaged(loadPersonComplaints, p.personId);
  const facts = [
    { label: "Registration ID", value: p.registrationId ?? "–" },
    { label: "Role", value: ROLE_LABEL[p.role] },
    { label: "Area", value: p.area ?? "Not recorded" },
    { label: "Rank", value: `${p.rank} of ${p.rankedOf} ${p.role}s` },
    { label: "Last updated", value: when(p.lastUpdated) },
    { label: "Policy", value: `Version ${p.policy.version}${p.policy.isDemonstration ? " (demonstration)" : ""}` },
  ];
  const counts = [
    { label: "Received", value: p.counts.received },
    { label: "Pending", value: p.counts.pending },
    { label: "Confirmed", value: p.counts.confirmed },
    { label: "Dismissed", value: p.counts.dismissed },
  ];

  return (
    <div className="flex max-w-[64rem] flex-col gap-4">
      <Card>
        {!embedded && (
          <PillLink href="/l1/leaderboard" className="self-start">
            <Icon name="prev" size={12} />
            Performance Leaderboard
          </PillLink>
        )}
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="font-display text-[1.6rem] leading-[1.15] tracking-[-0.035em] text-[#202631]">{p.name}</h2>
            <div className="mt-2 flex flex-wrap items-center gap-2.5">
              <PerformanceBandBadge band={p.band} large />
              {p.limitedHistory && (
                <span className="rounded-full bg-[#F6F7F9] px-3 py-1 text-[0.72rem] font-bold text-[#790017]">Limited history: few complaints on record</span>
              )}
            </div>
          </div>
          <div className="w-[12rem]">
            <p className={`${bigNumber} text-[3rem] text-[#202631]`} aria-label={`Score ${p.score} out of 100`}>
              {p.score}
              <span className="text-[1.1rem] text-muted"> / 100</span>
            </p>
            <PerformanceScoreBar score={p.score} band={p.band} showValue={false} />
          </div>
        </div>
        <dl className="m-0 grid grid-cols-2 gap-x-4 gap-y-3 rounded-[1.25rem] bg-[#F6F7F9] p-4 sm:grid-cols-3">
          {facts.map((f) => (
            <div key={f.label}>
              <dt className="text-[0.69rem] font-bold text-muted">{f.label}</dt>
              <dd className="m-0 text-[0.86rem] font-semibold text-[#202631]">{f.value}</dd>
            </div>
          ))}
        </dl>
        {p.pendingAttribution > 0 && (
          <p className="m-0 rounded-[0.9rem] bg-red-50 p-3 text-[0.82rem] text-[#790017]">
            {p.pendingAttribution} confirmed {p.pendingAttribution === 1 ? "outcome is" : "outcomes are"} pending attribution: no points are applied until an officer confirms who was responsible.
          </p>
        )}
      </Card>

      <div className="grid grid-cols-1 gap-4 min-[900px]:grid-cols-2">
        <Card>
          <CardHeading title="Complaints" subtitle="By where each one stands" />
          <div className="grid grid-cols-4 gap-2">
            {counts.map((c) => (
              <div key={c.label} className="rounded-[1rem] bg-[#F6F7F9] p-3 text-center">
                <p className={`${bigNumber} text-[1.6rem] text-[#202631]`}>{c.value}</p>
                <p className={`${muted} font-bold`}>{c.label}</p>
              </div>
            ))}
          </div>
        </Card>
        <Card>
          <CardHeading title="Effective actions" subtitle={`${p.activePoints} ${p.activePoints === 1 ? "point" : "points"} currently deducted`} />
          {p.effectiveActions.length === 0 ? (
            <p className={muted}>No approved action is in force.</p>
          ) : (
            <ul className="m-0 flex list-none flex-col gap-1.5 p-0 text-[0.84rem]">
              {p.effectiveActions.map((a) => (
                <li key={a.label} className="flex justify-between gap-3 border-b border-[#F0F1F4] pb-1.5 last:border-0">
                  <span>{a.label} × {a.count}</span>
                  <span className="font-bold tabular-nums">−{a.points}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card>
        <CardHeading title="Score history" subtitle="The score after each recorded change" />
        <PerformanceHistoryChart points={p.chart} available={p.chartAvailable} base={p.policy.baseScore} />
      </Card>

      <Card>
        <CardHeading title="Performance events" subtitle="Everything that changed the score, including reversals. Nothing is deleted." />
        <PerformanceEventTimeline data={history.data} loading={history.loading} error={history.error} onPage={history.setPage} onRetry={history.retry} />
      </Card>

      <Card>
        <CardHeading title="Complaints about this person" subtitle="Counts and outcomes only. Officers' reasoning and notes are not shown here." />
        {complaints.error && <p role="alert" className="m-0 rounded-[1rem] bg-red-50 p-3 text-[0.84rem] text-red-800">{complaints.error}</p>}
        <div className="overflow-x-auto" aria-busy={complaints.loading}>
          <table className="w-full min-w-[34rem] text-[0.81rem]">
            <thead>
              <tr className="text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted">
                <th className="py-1.5 pr-3">Reference</th><th className="pr-3">Date</th><th className="pr-3">Severity</th><th className="pr-3">Stage</th><th className="pr-3">Performance impact</th>
              </tr>
            </thead>
            <tbody>
              {complaints.data?.items.map((c) => (
                <tr key={c.complaintId} className="border-t border-[#F0F1F4]">
                  <td className="py-2 pr-3 font-bold">
                    {c.referenceNumber ?? `#${c.complaintId}`}
                    {complaintHref && <Link href={complaintHref(c.complaintId)} className="focus-ring ml-2 text-[#A50922] hover:underline">View Complaint</Link>}
                  </td>
                  <td className="pr-3">{day(c.complaintDate)}</td>
                  <td className="pr-3">{c.severity ?? "–"}</td>
                  <td className="pr-3">{STAGE[c.stage]}</td>
                  <td className="pr-3">{c.impact}{c.points > 0 ? ` (−${c.points})` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {complaints.data && complaints.data.items.length === 0 && <p className="py-5 text-center text-[0.86rem] text-muted">No complaints have been received about this person.</p>}
          {!complaints.data && !complaints.error && <p className="py-5 text-center text-[0.86rem] text-muted">Loading…</p>}
        </div>
        {complaints.data && complaints.data.total > complaints.data.pageSize && (
          <div className="flex gap-2">
            <button type="button" className="focus-ring cursor-pointer rounded-full border border-[#E5E7EB] px-3 py-1 text-[0.78rem] font-bold disabled:opacity-40" disabled={complaints.page === 1} onClick={() => complaints.setPage(complaints.page - 1)}>Previous</button>
            <button type="button" className="focus-ring cursor-pointer rounded-full border border-[#E5E7EB] px-3 py-1 text-[0.78rem] font-bold disabled:opacity-40" disabled={complaints.page * complaints.data.pageSize >= complaints.data.total} onClick={() => complaints.setPage(complaints.page + 1)}>Next</button>
          </div>
        )}
      </Card>

      <PerformancePolicyExplanation policy={p.policy} />
    </div>
  );
}

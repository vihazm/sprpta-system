"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { inputClass } from "@/components/dashboard/controls";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, PillButton, muted } from "@/components/dashboard/ui";
import { reportDownload } from "../api";
import { shortDate } from "../format";
import type { AreaReport, ReportCount, ReportMeasure, ReportRow } from "../types";
import { presets } from "./periods";

const download =
  "focus-ring inline-flex h-[2.1rem] cursor-pointer items-center justify-center whitespace-nowrap rounded-full border-[1.5px] border-crimson bg-crimson px-[0.95rem] text-[0.78rem] font-bold text-white transition-colors hover:bg-crimson-hover";

/** "up 3 from the period before", "down 1.5 …", "same as …" */
function change(current: number | null, previous: number | null, unit = ""): string {
  if (current === null || previous === null) return "no figure for the period before";
  const diff = Math.round((current - previous) * 10) / 10;
  if (diff === 0) return "same as the period before";
  return `${diff > 0 ? "up" : "down"} ${Math.abs(diff)}${unit} from the period before`;
}

// The area report (UI-L2 Reports): the figures of a chosen period beside the same number of days before it, with
// the PDF and CSV of exactly that period. The period lives in the address, so a view can be reloaded or shared.
export function ReportsPage({
  today,
  from,
  to,
  report,
  error,
}: {
  today: string; // read on the server, so the presets are the same on both sides
  from: string;
  to: string;
  report?: AreaReport;
  error?: string;
}) {
  const router = useRouter();
  const [customFrom, setCustomFrom] = useState(from);
  const [customTo, setCustomTo] = useState(to);
  const options = presets(today);
  const open = (a: string, b: string) => router.replace(`/l2/reports?from=${a}&to=${b}`);

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <CardHeading
            title="Area report"
            subtitle={report ? `${report.area}, ${shortDate(report.dateFrom)} to ${shortDate(report.dateTo)}` : "Choose a period"}
          />
          {report && (
            <div className="flex flex-wrap gap-2">
              <a className={download} href={reportDownload("pdf", report.dateFrom, report.dateTo)}>
                Download PDF
              </a>
              <a className={download} href={reportDownload("csv", report.dateFrom, report.dateTo)}>
                Download CSV
              </a>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Period">
          {options.map((p) => (
            <PillButton key={p.key} primary={p.from === from && p.to === to} onClick={() => open(p.from, p.to)}>
              {p.label}
            </PillButton>
          ))}
        </div>
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            open(customFrom, customTo);
          }}
        >
          <label className="flex flex-col gap-1 text-[0.78rem] font-bold">
            From
            <input
              type="date"
              required
              max={today}
              className={`${inputClass} !h-[2.1rem] !w-[10.5rem] !rounded-full !text-[0.78rem]`}
              value={customFrom}
              onChange={(e) => setCustomFrom(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-[0.78rem] font-bold">
            To
            <input
              type="date"
              required
              max={today}
              className={`${inputClass} !h-[2.1rem] !w-[10.5rem] !rounded-full !text-[0.78rem]`}
              value={customTo}
              onChange={(e) => setCustomTo(e.target.value)}
            />
          </label>
          <button type="submit" className="focus-ring h-[2.1rem] cursor-pointer rounded-full border-[1.5px] border-[#E5E7EB] bg-white px-[0.95rem] text-[0.78rem] font-bold hover:border-crimson hover:text-crimson">
            Show custom period
          </button>
        </form>
        {error && <Note tone="alert">{error}</Note>}
      </Card>

      {report && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Figure label="Received" note="forwarded to your area" value={report.received} />
            <Figure label="Decided" note="solution document created" value={report.decided} />
            <Figure label="Closed" value={report.closed} />
            <Figure label="Escalated to Level 3" value={report.escalated} />
            <Figure label="Overdue right now" note="a snapshot of today" overdue={report.overdueNow} />
            <MeasureFigure
              label="Average days to decide"
              note="from registration, without time spent Incomplete"
              value={report.averageDecideDays}
              unit=" days"
            />
            <MeasureFigure
              label="Decided on time"
              note="share that met the decide-by target"
              value={report.onTimePercent}
              unit="%"
              percent
            />
          </div>
          <p className={muted}>
            Compared with {shortDate(report.previousFrom)} to {shortDate(report.previousTo)}. Counts and days only: no names or
            contact details.
          </p>
          <div className="grid gap-4 lg:grid-cols-2">
            <Breakdown title="Cases by category" subtitle="Received in the period" rows={report.byCategory} />
            <Breakdown title="Cases by severity" subtitle="Received in the period" rows={report.bySeverity} />
            <Breakdown title="Decision outcomes" subtitle="Of the cases decided in the period" rows={report.byOutcome} />
            <Breakdown title="Actions taken" subtitle="Of the cases decided in the period" rows={report.byAction} />
          </div>
        </>
      )}
    </div>
  );
}

const tile = "flex flex-col gap-1 rounded-[1.4rem] bg-white p-5 shadow-[0_1px_2px_rgba(60,20,30,0.05),0_0_0_1px_rgba(60,20,30,0.03)]";
const big = "font-display text-[2.1rem] font-extrabold leading-none tracking-[-0.035em] tabular-nums";

function Figure({
  label,
  note,
  value,
  overdue,
}: {
  label: string;
  note?: string;
  value?: ReportCount;
  overdue?: number;
}) {
  return (
    <div className={tile}>
      <span className="text-[0.8rem] font-bold">{label}</span>
      <span className={big}>{value ? value.current : overdue}</span>
      {value && <span className={muted}>{change(value.current, value.previous)}</span>}
      {note && <span className={muted}>{note}</span>}
    </div>
  );
}

function MeasureFigure({
  label,
  note,
  value,
  unit,
  percent = false,
}: {
  label: string;
  note: string;
  value: ReportMeasure;
  unit: string;
  percent?: boolean;
}) {
  return (
    <div className={tile}>
      <span className="text-[0.8rem] font-bold">{label}</span>
      <span className={big}>{value.current === null ? "–" : percent ? `${value.current}%` : value.current}</span>
      <span className={muted}>{change(value.current, value.previous, percent ? " points" : unit)}</span>
      <span className={muted}>{note}</span>
    </div>
  );
}

function Breakdown({ title, subtitle, rows }: { title: string; subtitle: string; rows: ReportRow[] }) {
  const most = Math.max(1, ...rows.map((r) => r.current));
  return (
    <Card className="gap-3">
      <CardHeading title={title} subtitle={subtitle} />
      {rows.length === 0 && <Note>Nothing in this period.</Note>}
      <ul className="m-0 flex list-none flex-col gap-2.5 p-0">
        {rows.map((r) => (
          <li key={r.key} className="flex flex-col gap-1">
            <span className="flex items-baseline justify-between gap-3 text-[0.86rem]">
              <b className="font-bold">{r.label}</b>
              <span className="tabular-nums">
                <b className="font-extrabold">{r.current}</b>
                <span className="ml-2 text-[0.75rem] text-muted">{change(r.current, r.previous)}</span>
              </span>
            </span>
            <span className="h-1.5 overflow-hidden rounded-full bg-[#f1ebed]">
              <span className="block h-full rounded-full bg-crimson" style={{ width: `${(r.current / most) * 100}%` }} />
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

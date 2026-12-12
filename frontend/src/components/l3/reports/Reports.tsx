"use client";

import { useState } from "react";
import { statusName } from "@/components/admin/complaint-status";
import { Field, inputClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, PillButton, muted } from "@/components/dashboard/ui";
import { RECOMMENDATION_STATUS_LABEL, RECOMMENDATION_TYPE_LABEL } from "@/components/l2/format";
import { STATUS_LABEL } from "@/components/l2/status";
import { type Report, type ReportFilters, type ReportOptions, type ReportType, FILTERS_OF, emptyFilters, exportUrl, runReport } from "./api";

const TYPES: { type: ReportType; label: string; about: string }[] = [
  { type: "cases", label: "Complaint register", about: "Every registered complaint, with its status and whether it is overdue." },
  { type: "decisions", label: "Decisions and outcomes", about: "The cases decided, with the action, the outcome and who decided." },
  { type: "recommendations", label: "Recommendations", about: "Improvement suggestions and commendations, with their status." },
];
const CASE_STATUSES = [...Object.keys(STATUS_LABEL), "incomplete", "rejected"];
const th = "whitespace-nowrap px-2.5 py-1 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";

function Choose({ id, label, all, value, onChange, children }: {
  id: string;
  label: string;
  all: string;
  value: string;
  onChange: (value: string) => void;
  children: React.ReactNode;
}) {
  return (
    <Field label={label} htmlFor={id}>
      <select id={id} className={inputClass} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{all}</option>
        {children}
      </select>
    </Field>
  );
}

// Reports and export (UI-L3-07): choose a report, set the filters, run it, then export the whole report as CSV.
// The preview shows the first rows only. A report holds no complainant name or contact.
export function Reports({ options }: { options: ReportOptions }) {
  const [type, setType] = useState<ReportType>("cases");
  const [filters, setFilters] = useState<ReportFilters>(emptyFilters);
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  const change = (patch: Partial<ReportFilters>) => setFilters((f) => ({ ...f, ...patch }));
  const uses = (field: keyof ReportFilters) => FILTERS_OF[type].includes(field);

  function choose(next: ReportType) {
    setType(next);
    setReport(null); // the rows on screen belong to the report that was run
    setError(null);
  }

  async function run() {
    setRunning(true);
    const result = await runReport(type, filters);
    setRunning(false);
    setError(result.ok ? null : result.message);
    if (result.ok) setReport(result.data);
  }

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeading title="Reports" subtitle="Choose a report, set the filters and run it. Export downloads every row as a CSV file." />
        <div className="grid grid-cols-1 gap-2.5 min-[900px]:grid-cols-3" role="group" aria-label="Report type">
          {TYPES.map((t) => (
            <button
              key={t.type}
              type="button"
              aria-pressed={type === t.type}
              onClick={() => choose(t.type)}
              className={`focus-ring cursor-pointer rounded-[1.1rem] border-[1.5px] p-3.5 text-left transition-colors ${
                type === t.type ? "border-crimson bg-crimson/5" : "border-[#E5E7EB] bg-white hover:border-crimson"
              }`}
            >
              <span className="block text-[0.9rem] font-extrabold">{t.label}</span>
              <span className={muted}>{t.about}</span>
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 gap-3 min-[640px]:grid-cols-3 min-[1200px]:grid-cols-6">
          <Field label="From" htmlFor="report-from">
            <input id="report-from" type="date" className={inputClass} value={filters.from} max={filters.to || undefined} onChange={(e) => change({ from: e.target.value })} />
          </Field>
          <Field label="To" htmlFor="report-to">
            <input id="report-to" type="date" className={inputClass} value={filters.to} min={filters.from || undefined} onChange={(e) => change({ to: e.target.value })} />
          </Field>
          {uses("areaId") && (
            <Choose id="report-area" label="Area" all="All areas" value={filters.areaId} onChange={(areaId) => change({ areaId })}>
              {options.areas.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </Choose>
          )}
          {uses("categoryId") && (
            <Choose id="report-category" label="Category" all="All categories" value={filters.categoryId} onChange={(categoryId) => change({ categoryId })}>
              {options.categories.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </Choose>
          )}
          {uses("severityId") && (
            <Choose id="report-severity" label="Severity" all="All severities" value={filters.severityId} onChange={(severityId) => change({ severityId })}>
              {options.severities.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </Choose>
          )}
          {uses("status") && (
            <Choose id="report-status" label="Status" all="Any status" value={filters.status} onChange={(status) => change({ status })}>
              {CASE_STATUSES.map((s) => <option key={s} value={s}>{statusName(s)}</option>)}
            </Choose>
          )}
          {uses("recommendationType") && (
            <Choose id="report-type" label="Type" all="All types" value={filters.recommendationType} onChange={(recommendationType) => change({ recommendationType })}>
              {Object.entries(RECOMMENDATION_TYPE_LABEL).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </Choose>
          )}
          {uses("recommendationStatus") && (
            <Choose id="report-rec-status" label="Status" all="Any status" value={filters.recommendationStatus} onChange={(recommendationStatus) => change({ recommendationStatus })}>
              {Object.entries(RECOMMENDATION_STATUS_LABEL).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </Choose>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 border-t border-[#f1ebed] pt-3.5">
          <PillButton primary disabled={running} onClick={run}>
            <Icon name="check" size={14} />
            {running ? "Running…" : "Run report"}
          </PillButton>
          <PillButton onClick={() => window.location.assign(exportUrl(type, filters))}>
            <Icon name="download" size={14} />
            Export CSV
          </PillButton>
          <button
            type="button"
            onClick={() => {
              setFilters(emptyFilters);
              setReport(null);
            }}
            className="focus-ring ml-auto cursor-pointer text-[0.78rem] font-extrabold text-crimson-hover hover:underline"
          >
            Reset filters
          </button>
        </div>
        {error && <Note tone="alert">{error}</Note>}
      </Card>

      {report && (
        <Card>
          <CardHeading
            title={report.title}
            subtitle={
              report.total === 0
                ? "Nothing matches these filters."
                : `${report.total} ${report.total === 1 ? "row" : "rows"}${report.rows.length < report.total ? `, the first ${report.rows.length} shown. The export has them all.` : ""}`
            }
          />
          {report.rows.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full border-separate border-spacing-y-1 text-[0.81rem]">
                <thead>
                  <tr>{report.columns.map((c) => <th key={c} className={th}>{c}</th>)}</tr>
                </thead>
                <tbody>
                  {report.rows.map((row, i) => (
                    <tr key={i} className="*:bg-[#faf6f7] *:px-2.5 *:py-2.5 *:first:rounded-l-[1.1rem] *:last:rounded-r-[1.1rem]">
                      {row.map((cell, j) => <td key={j} className="max-w-[20rem] truncate">{cell}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}

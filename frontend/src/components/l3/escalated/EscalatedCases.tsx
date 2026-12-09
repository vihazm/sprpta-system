"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { inputClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { OverdueBadge } from "@/components/dashboard/OverdueBadge";
import { SEVERITY_LABEL, SeverityChip, type Severity } from "@/components/dashboard/severity";
import { Card, CardHeading, PillButton, muted } from "@/components/dashboard/ui";
import { dayMonth, dayMonthTime, dueText } from "@/components/l2/format";
import { StatusTag } from "@/components/l2/status";
import { listEscalated } from "../api";
import type { EscalatedCase, EscalatedPage, EscalatedView } from "../types";

const TABS: { view: EscalatedView | null; label: string }[] = [
  { view: null, label: "All" },
  { view: "waiting", label: "Waiting for me" },
  { view: "decided", label: "Decided by me" },
  { view: "overdue", label: "Overdue" },
];
const SEVERITIES: (Severity | null)[] = [null, "critical", "high", "medium", "low"];

const columns = "grid items-center gap-3 grid-cols-[10.5rem_minmax(0,1fr)_minmax(0,1.3fr)_5.5rem_11.5rem_9.5rem]";
const th = "text-[0.76rem] font-bold uppercase tracking-[0.07em] text-muted";

// The cases escalated to Level 3 (UI-L3-03): the ones waiting for a decision and the ones Level 3 already decided.
// The view lives in the address (/l3/escalated?view=waiting), so a view can be reloaded or shared.
export function EscalatedCases({ view, initial }: { view: EscalatedView | null; initial?: EscalatedPage }) {
  const router = useRouter();
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [severity, setSeverity] = useState<Severity | null>(null);
  const [page, setPage] = useState(1);
  const key = `${view}|${severity}|${search}|${page}`;
  const [answer, setAnswer] = useState<{ key: string; page?: EscalatedPage; error?: string } | null>(
    initial ? { key, page: initial } : null,
  );
  const firstViewShown = useRef(initial !== undefined);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(typed.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [typed]);

  useEffect(() => {
    if (firstViewShown.current) {
      firstViewShown.current = false;
      return;
    }
    let current = true;
    void listEscalated({ view, severity, search, page }).then((result) => {
      if (current) setAnswer(result.ok ? { key, page: result.data } : { key, error: result.message });
    });
    return () => {
      current = false;
    };
  }, [view, severity, search, page, key]);

  const loading = answer?.key !== key;
  const data = answer?.page;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.pageSize)) : 1;
  const firstRow = data ? (data.page - 1) * data.pageSize : 0;

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <CardHeading
          title="Escalated cases"
          subtitle="Cases Level 2 could not resolve, with the officer's reason. Open one to decide it."
        />
        <div className="flex flex-wrap items-center gap-2">
          <label className="relative block">
            <span className="sr-only">Search cases</span>
            <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted">
              <Icon name="search" size={14} />
            </span>
            <input
              type="search"
              className={`${inputClass} !h-[2.1rem] !w-[15rem] !rounded-full !pl-9 !text-[0.78rem]`}
              placeholder="Search reference, vehicle, subject"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
            />
          </label>
          <PillButton
            onClick={() => {
              setSeverity(SEVERITIES[(SEVERITIES.indexOf(severity) + 1) % SEVERITIES.length]);
              setPage(1);
            }}
          >
            Severity: {severity ? SEVERITY_LABEL[severity] : "All"}
          </PillButton>
        </div>
      </div>

      <div className="flex flex-wrap gap-2" role="group" aria-label="View">
        {TABS.map((tab) => (
          <PillButton
            key={tab.label}
            primary={view === tab.view}
            onClick={() => {
              setPage(1);
              router.replace(tab.view ? `/l3/escalated?view=${tab.view}` : "/l3/escalated");
            }}
          >
            {tab.label}
            {data && <span className="tabular-nums opacity-80">· {data.counts[tab.view ?? "all"] ?? 0}</span>}
          </PillButton>
        ))}
      </div>

      {answer?.error && <Note tone="alert">{answer.error}</Note>}

      <div className="overflow-x-auto">
        <div className={`min-w-[66rem] transition-opacity ${loading ? "opacity-60" : ""}`}>
          <div className={`${columns} px-3 pb-1`}>
            <span className={th}>Reference</span>
            <span className={th}>Case</span>
            <span className={th}>Why it was escalated</span>
            <span className={th}>Severity</span>
            <span className={th}>Status</span>
            <span className={th}>Next target</span>
          </div>
          <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
            {data?.items.map((c) => (
              <li key={c.id}>
                <Row c={c} />
              </li>
            ))}
          </ul>
          {!data && !answer?.error && <p className="py-8 text-center text-[0.86rem] text-muted">Loading cases…</p>}
          {data?.items.length === 0 && (
            <p className="py-8 text-center text-[0.86rem] text-muted">
              {search ? "No case matches your search." : "No cases here. Escalated cases appear when Level 2 passes them on."}
            </p>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#f1ebed] pt-3">
        <p className={muted}>
          {data && data.total > 0
            ? `Showing ${firstRow + 1} to ${firstRow + data.items.length} of ${data.total}.`
            : "Nothing to show"}
        </p>
        {data && pages > 1 && (
          <div className="flex gap-2">
            <PillButton disabled={data.page === 1} onClick={() => setPage(data.page - 1)}>
              <Icon name="prev" size={12} />
              Previous
            </PillButton>
            <PillButton disabled={data.page === pages} onClick={() => setPage(data.page + 1)}>
              Next
              <Icon name="next" size={12} />
            </PillButton>
          </div>
        )}
      </div>
    </Card>
  );
}

function Row({ c }: { c: EscalatedCase }) {
  return (
    <Link
      href={`/l3/cases/${c.id}`}
      className={`focus-ring ${columns} w-full rounded-[1.1rem] border-[1.5px] border-transparent px-3 py-2.5 text-left transition-colors duration-100 ${
        c.overdue ? "bg-red-50 hover:bg-red-100/70" : "hover:bg-[#f7f4f5]"
      }`}
    >
      <b className="whitespace-nowrap text-[0.85rem] font-extrabold text-crimson-hover">{c.reference}</b>
      <span className="min-w-0">
        <span className="block truncate text-[1rem] font-bold">{c.subject ?? "No subject"}</span>
        <span className="text-[0.78rem] font-bold text-muted">
          {[c.vehicle, c.area && `${c.area} area`].filter(Boolean).join(" · ")}
        </span>
      </span>
      <span className="min-w-0">
        <span className="line-clamp-2 text-[0.84rem] leading-[1.4]">{c.reason}</span>
        <span className="text-[0.75rem] font-bold text-muted">
          {c.escalatedBy} · {dayMonth(c.escalatedAt)}
        </span>
      </span>
      <span>
        <SeverityChip severity={c.severity} large />
      </span>
      <span className="flex flex-wrap items-center gap-1.5">
        <StatusTag status={c.status} large />
        {c.overdue && <OverdueBadge large />}
      </span>
      <span className="min-w-0">
        <span
          suppressHydrationWarning // counted from the current time, which moves on between server and browser
          className={`block text-[0.85rem] font-extrabold ${c.overdue ? "text-red-800" : "text-slate-600"}`}
        >
          {dueText(c)}
        </span>
        {c.dueAt && <span className="text-[0.78rem] font-bold text-muted">{dayMonthTime(c.dueAt)}</span>}
      </span>
    </Link>
  );
}

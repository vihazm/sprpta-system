"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, PillButton, muted } from "@/components/dashboard/ui";
import { loadWatchlistCases } from "../api";
import { ACTION_LABEL, OUTCOME_LABEL, shortDate } from "../format";
import { StatusTag } from "../status";
import type { WatchlistCase, WatchlistData, WatchlistKind, WatchlistRow } from "../types";

const LARGE_COLUMNS = "lg:grid-cols-[minmax(0,1.5fr)_6rem_7rem_8rem_minmax(0,1.2fr)_minmax(0,1.2fr)]";
const HEAD = "text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";

const TABS: { kind: WatchlistKind; label: string }[] = [
  { kind: "vehicles", label: "Buses" },
  { kind: "owners", label: "Operators" },
];

/** "2 warnings, 1 fine" */
function actionsText(row: WatchlistRow): string {
  if (row.actions.length === 0) return "None yet";
  return row.actions
    .map((a) => `${a.count} ${ACTION_LABEL[a.action].toLowerCase()}${a.count > 1 ? "s" : ""}`)
    .join(", ");
}

// The repeat-offender watchlist (UI-L2 Watchlist): the buses, or the operators (bus owners), with repeated
// complaints in the officer's own area. There are no limits to set: the rule is fixed and stated on the page.
// These are complaints, not findings, so nothing here names anyone guilty.
export function WatchlistPage({ data, open }: { data?: WatchlistData; open: number | null }) {
  const router = useRouter();
  const kind = data?.kind ?? "vehicles";

  return (
    <Card>
      <CardHeading
        title="Watchlist"
        subtitle={
          data
            ? `Buses and operators with ${data.minComplaints} or more complaints in the last ${data.months} months, in your area.`
            : "Buses and operators with repeated complaints."
        }
      />
      <div className="flex flex-wrap gap-2" role="group" aria-label="Show">
        {TABS.map((t) => (
          <PillButton key={t.kind} primary={kind === t.kind} onClick={() => router.replace(`/l2/watchlist?kind=${t.kind}`)}>
            {t.label}
          </PillButton>
        ))}
      </div>
      <Note tone="rose">
        These are complaints, not findings. A complaint says what was reported; the decision on each case says what was
        found. Use this list to look closer, then escalate or act on the evidence of the cases.
      </Note>
      {!data && <Note tone="alert">The watchlist could not be loaded. Please try again in a moment.</Note>}
      {data && data.unmatched > 0 && (
        <Note>
          {data.unmatched} {data.unmatched === 1 ? "complaint" : "complaints"} in this period have no recorded{" "}
          {kind === "owners" ? "owner" : "bus"}, so they cannot be grouped and are not included.
        </Note>
      )}
      {data?.items.length === 0 && (
        <p className="py-8 text-center text-[0.86rem] text-muted">
          No {kind === "owners" ? "operator" : "bus"} has reached {data.minComplaints} complaints in the last {data.months} months.
        </p>
      )}
      {data && data.items.length > 0 && (
        <div className={`hidden gap-x-4 px-4 lg:grid ${LARGE_COLUMNS}`} aria-hidden="true">
          <span className={HEAD}>{kind === "owners" ? "Operator" : "Bus"}</span>
          <span className={HEAD}>Complaints</span>
          <span className={HEAD}>Substantiated</span>
          <span className={HEAD}>Latest</span>
          <span className={HEAD}>Most common category</span>
          <span className={HEAD}>Actions taken</span>
        </div>
      )}
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {data?.items.map((row) => (
          <Item key={`${kind}-${row.id}`} row={row} kind={kind} startOpen={row.id === open && kind === "vehicles"} />
        ))}
      </ul>
    </Card>
  );
}

function Item({ row, kind, startOpen }: { row: WatchlistRow; kind: WatchlistKind; startOpen: boolean }) {
  const [expanded, setExpanded] = useState(startOpen);
  const [cases, setCases] = useState<WatchlistCase[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!expanded || cases) return;
    let current = true;
    void loadWatchlistCases(kind, row.id).then((result) => {
      if (!current) return;
      if (result.ok) setCases(result.data);
      else setError(result.message);
    });
    return () => {
      current = false;
    };
  }, [expanded, cases, kind, row.id]);

  return (
    <li id={`${kind}-${row.id}`} className={`scroll-mt-4 rounded-[1.1rem] border-[1.5px] ${expanded ? "border-crimson" : "border-[#f1ebed]"}`}>
      <button
        type="button"
        aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}
        className={`focus-ring grid w-full cursor-pointer grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] items-center gap-x-4 gap-y-1 rounded-[1.1rem] px-4 py-3 text-left hover:bg-[#f7f4f5] ${LARGE_COLUMNS}`}
      >
        <span className="min-w-0">
          <b className="block break-words text-[1rem] font-extrabold">{row.name}</b>
          <span className={muted}>{kind === "vehicles" ? (row.vehicleType ?? "Vehicle") : `${row.buses} ${row.buses === 1 ? "bus" : "buses"}`}</span>
        </span>
        <Fact label="Complaints" value={String(row.complaints)} strong />
        <Fact label="Substantiated" value={String(row.substantiated)} />
        <Fact label="Latest" value={shortDate(row.latest)} />
        <Fact label="Most common category" value={row.topCategory ?? "–"} />
        <Fact label="Actions taken" value={actionsText(row)} />
      </button>
      {expanded && (
        <div className="flex flex-col gap-1 border-t border-[#f1ebed] px-4 py-3">
          {error && <Note tone="alert">{error}</Note>}
          {!cases && !error && <p className={muted}>Loading cases…</p>}
          {cases?.map((c) => (
            <Link
              key={c.id}
              href={`/l2/cases/${c.id}`}
              className="focus-ring -mx-2 grid grid-cols-1 items-center gap-1 rounded-xl px-2 py-2 hover:bg-[#f7f4f5] md:grid-cols-[9.5rem_minmax(0,1fr)_7rem_auto]"
            >
              <b className="text-[0.8rem] font-extrabold text-crimson-hover">{c.reference}</b>
              <span className="min-w-0">
                <span className="block truncate text-[0.86rem] font-bold">{c.subject ?? "No subject"}</span>
                <span className={muted}>
                  {kind === "owners" && c.vehicle ? `${c.vehicle} · ` : ""}
                  {c.category ?? "No category"}
                  {c.action && c.outcome ? ` · ${OUTCOME_LABEL[c.outcome]}, ${ACTION_LABEL[c.action].toLowerCase()}` : ""}
                </span>
              </span>
              <span className="text-[0.78rem] font-bold text-slate-600">{shortDate(c.registeredAt)}</span>
              <StatusTag status={c.status} />
            </Link>
          ))}
        </div>
      )}
    </li>
  );
}

function Fact({ label, value, strong = false }: { label: string; value: string; strong?: boolean }) {
  return (
    <span className="min-w-0">
      <span className="block text-[0.66rem] font-bold uppercase tracking-[0.07em] text-muted lg:sr-only">{label}</span>
      <span className={`block truncate text-[0.86rem] ${strong ? "font-extrabold" : "font-semibold"}`}>{value}</span>
    </span>
  );
}

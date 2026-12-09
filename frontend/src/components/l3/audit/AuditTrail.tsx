"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { statusName } from "@/components/admin/complaint-status";
import { Field, inputClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, PillButton, muted } from "@/components/dashboard/ui";
import { TIME_ZONE } from "@/components/dashboard/dates";
import { historyText } from "@/components/l2/format";
import { ROLE_LABEL, isRole } from "@/lib/roles";
import { type AuditEntry, type AuditPage, type AuditQuery, loadAudit } from "./api";

const th = "whitespace-nowrap px-2.5 py-1 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";
const noFilters: Omit<AuditQuery, "page"> = { userId: "", caseRef: "", action: "", from: "", to: "" };

// The exact server time, to the second: this is the record, not a summary.
const when = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "medium", timeZone: TIME_ZONE });

const roleName = (role: string) => (isRole(role) ? ROLE_LABEL[role] : role === "system" ? "System" : role);

// The audit trail (UI-L3-08): read-only, newest first. Filter by user, case, action and dates. There is no control
// that edits, deletes or exports an entry, and the database refuses to change one.
export function AuditTrail({ initial }: { initial?: AuditPage }) {
  const [filters, setFilters] = useState(noFilters);
  const [search, setSearch] = useState(""); // the case, once typing has paused
  const [page, setPage] = useState(1);
  const [data, setData] = useState<AuditPage | null>(initial ?? null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      setFilters((f) => ({ ...f, caseRef: search.trim() }));
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  const firstShown = useRef(initial !== undefined);
  useEffect(() => {
    if (firstShown.current) {
      firstShown.current = false;
      return;
    }
    let current = true;
    setLoading(true);
    void loadAudit({ ...filters, page }).then((result) => {
      if (!current) return; // a newer request has replaced this one
      setLoading(false);
      setError(result.ok ? null : result.message);
      if (result.ok) setData(result.data);
    });
    return () => {
      current = false;
    };
  }, [filters, page]);

  const change = (patch: Partial<typeof noFilters>) => {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(1);
  };
  const filtered = Object.values(filters).some(Boolean);
  const pages = data ? Math.max(1, Math.ceil(data.total / data.pageSize)) : 1;
  const firstRow = data ? (data.page - 1) * data.pageSize : 0;

  return (
    <Card>
      <CardHeading
        title="Audit trail"
        subtitle="Every action and status change, as the server recorded it. Entries cannot be edited or deleted."
        action={
          filtered && (
            <button
              type="button"
              className="focus-ring cursor-pointer rounded text-[0.78rem] font-bold text-crimson hover:underline"
              onClick={() => {
                setSearch("");
                change(noFilters);
              }}
            >
              Clear filters
            </button>
          )
        }
      />

      <div className="grid grid-cols-1 gap-3 min-[640px]:grid-cols-2 min-[1200px]:grid-cols-5">
        <Field label="User" htmlFor="audit-user">
          <select id="audit-user" className={inputClass} value={filters.userId} onChange={(e) => change({ userId: e.target.value })}>
            <option value="">Every user</option>
            {data?.users.map((u) => (
              <option key={u.id} value={u.id}>{u.name}</option>
            ))}
          </select>
        </Field>
        <Field label="Case" htmlFor="audit-case">
          <input id="audit-case" type="search" className={inputClass} placeholder="Reference number" value={search} onChange={(e) => setSearch(e.target.value)} />
        </Field>
        <Field label="Action" htmlFor="audit-action">
          <select id="audit-action" className={inputClass} value={filters.action} onChange={(e) => change({ action: e.target.value })}>
            <option value="">Every action</option>
            {data?.actions.map((a) => (
              <option key={a} value={a}>{historyText({ action: a })}</option>
            ))}
          </select>
        </Field>
        <Field label="From" htmlFor="audit-from">
          <input id="audit-from" type="date" className={inputClass} value={filters.from} max={filters.to || undefined} onChange={(e) => change({ from: e.target.value })} />
        </Field>
        <Field label="To" htmlFor="audit-to">
          <input id="audit-to" type="date" className={inputClass} value={filters.to} min={filters.from || undefined} onChange={(e) => change({ to: e.target.value })} />
        </Field>
      </div>

      {error && <Note tone="alert">{error}</Note>}

      <div className={`overflow-x-auto transition-opacity ${loading ? "opacity-60" : ""}`}>
        <table className="w-full min-w-[56rem] border-separate border-spacing-y-1 text-[0.81rem]">
          <thead>
            <tr>
              <th className={th}>Time</th>
              <th className={th}>User</th>
              <th className={th}>Action</th>
              <th className={th}>Case or object</th>
              <th className={th}>Status change</th>
              <th className={th}>Reason</th>
            </tr>
          </thead>
          <tbody>
            {data?.items.map((e) => (
              <Row key={e.id} e={e} />
            ))}
          </tbody>
        </table>
        {(!data || data.items.length === 0) && (
          <p className="py-8 text-center text-[0.86rem] text-muted">
            {data ? "No entry matches these filters." : error ? "" : "Loading…"}
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#f1ebed] pt-3">
        <p className={muted}>
          {data && data.total > 0 ? `Showing ${firstRow + 1} to ${firstRow + data.items.length} of ${data.total}.` : "Nothing to show"}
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

function Row({ e }: { e: AuditEntry }) {
  return (
    <tr className="align-top *:bg-[#faf6f7] *:px-2.5 *:py-2.5 *:first:rounded-l-[1.1rem] *:last:rounded-r-[1.1rem]">
      <td className="whitespace-nowrap tabular-nums">{when.format(new Date(e.occurredAt))}</td>
      <td className="whitespace-nowrap">
        <b className="block font-extrabold">{e.actor ?? (e.role === "cp" ? "Complainant" : "System")}</b>
        <span className={muted}>{roleName(e.role)}</span>
      </td>
      <td>
        <span className="block font-bold">{historyText(e)}</span>
        <span className={muted}>{e.action}</span>
      </td>
      <td className="whitespace-nowrap">
        {e.reference && e.openable && e.caseId ? (
          <Link href={`/l3/cases/${e.caseId}`} className="focus-ring font-extrabold text-crimson-hover hover:underline">
            {e.reference}
          </Link>
        ) : e.reference ? (
          <b className="font-extrabold">{e.reference}</b>
        ) : (
          <span className={muted}>{e.entityId ? `${e.entityType} ${e.entityId}` : e.entityType}</span>
        )}
      </td>
      <td className="whitespace-nowrap">
        {e.toStatus ? `${e.fromStatus ? `${statusName(e.fromStatus)} to ` : ""}${statusName(e.toStatus)}` : "–"}
      </td>
      <td className="min-w-[12rem] max-w-[22rem] text-slate-700">{e.reason ?? "–"}</td>
    </tr>
  );
}

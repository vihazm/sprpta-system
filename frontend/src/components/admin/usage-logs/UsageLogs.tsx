"use client";

import { useEffect, useRef, useState } from "react";
import { formatNumber } from "@/components/admin/dashboard/format";
import { Field, iconButton, inputClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { Card, Chip, muted, type ChipTone } from "@/components/dashboard/ui";
import { loadUsage, type UsageEvent, type UsagePage, type UsageRole } from "./api";

const th = "px-2.5 py-1 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";

const EVENTS: { value: UsageEvent | null; label: string; count: keyof UsagePage["counts"] }[] = [
  { value: null, label: "All", count: "all" },
  { value: "login", label: "Signed in", count: "login" },
  { value: "logout", label: "Signed out", count: "logout" },
  { value: "login_failed", label: "Failed", count: "login_failed" },
];
const EVENT_CHIP: Record<UsageEvent, { label: string; tone: ChipTone }> = {
  login: { label: "Signed in", tone: "ok" },
  logout: { label: "Signed out", tone: "info" },
  login_failed: { label: "Failed sign-in", tone: "crit" },
};
const ROLES: { value: UsageRole; label: string }[] = [
  { value: "l1", label: "Level 1" },
  { value: "l2", label: "Level 2" },
  { value: "l3", label: "Level 3" },
  { value: "admin", label: "Administrator" },
  { value: "implementing_staff", label: "Implementing staff" },
  { value: "portal", label: "Portal (complainants)" },
];

// A fixed locale and time zone keep the server and the browser rendering the same text.
const when = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Colombo" });

// The Usage logs screen (UI-AD-10): every sign-in, sign-out and failed sign-in, newest first. Separate from the
// audit trail. Staff are shown by name; complainants are masked, and the last part of each IP address is hidden.
export function UsageLogs({ initial }: { initial?: UsagePage }) {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState(""); // the query, once typing has paused
  const [event, setEvent] = useState<UsageEvent | null>(null);
  const [role, setRole] = useState<UsageRole | null>(null);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<UsagePage | null>(initial ?? null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(query.trim());
      setPage(1);
    }, 250);
    return () => clearTimeout(timer);
  }, [query]);

  const firstPageShown = useRef(initial !== undefined);
  useEffect(() => {
    if (firstPageShown.current) {
      firstPageShown.current = false; // the page already came with its first page
      return;
    }
    let current = true;
    void loadUsage({ search, event, role, dateFrom, dateTo, page }).then((result) => {
      if (!current) return; // a newer request has replaced this one
      setLoadError(result.ok ? null : result.message);
      if (result.ok) setData(result.data);
    });
    return () => {
      current = false;
    };
  }, [search, event, role, dateFrom, dateTo, page]);

  // Any change to the filters starts again from the first page.
  function filterBy(change: () => void) {
    change();
    setPage(1);
  }

  const rows = data?.items ?? [];
  const pageCount = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const firstRow = data ? (data.page - 1) * data.page_size : 0;
  const filtered = Boolean(search || role || dateFrom || dateTo);

  return (
    <Card className="gap-[0.9rem]">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-[1.25rem] font-extrabold tracking-[-0.015em]">Usage logs</h2>
          <p className={`mt-0.5 ${muted}`}>Sign-ins, sign-outs and failed sign-ins, newest first</p>
        </div>
        {filtered && (
          <button
            type="button"
            className="focus-ring cursor-pointer rounded text-[0.78rem] font-bold text-crimson hover:underline"
            onClick={() =>
              filterBy(() => {
                setQuery("");
                setSearch("");
                setRole(null);
                setDateFrom("");
                setDateTo("");
              })
            }
          >
            Clear filters
          </button>
        )}
      </div>

      <div className="flex flex-wrap gap-1 self-start rounded-full bg-field p-1">
        {EVENTS.map((tab) => (
          <button
            key={tab.label}
            type="button"
            aria-pressed={event === tab.value}
            onClick={() => filterBy(() => setEvent(tab.value))}
            className={`focus-ring inline-flex cursor-pointer items-center gap-[0.45rem] rounded-full px-3.5 py-2 text-[0.78rem] font-bold transition-colors ${
              event === tab.value ? "bg-ink text-white" : "text-muted hover:text-ink"
            }`}
          >
            {tab.label}
            {data && <span className="font-bold opacity-70">{formatNumber(data.counts[tab.count])}</span>}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-3 min-[640px]:grid-cols-2 min-[1100px]:grid-cols-4">
        <Field label="Staff name or login" htmlFor="usage-search">
          <input
            id="usage-search"
            type="search"
            className={inputClass}
            placeholder="Search staff"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </Field>
        <Field label="Role" htmlFor="usage-role">
          <select
            id="usage-role"
            className={inputClass}
            value={role ?? ""}
            onChange={(e) => filterBy(() => setRole((e.target.value || null) as UsageRole | null))}
          >
            <option value="">Every role</option>
            {ROLES.map((r) => (
              <option key={r.value} value={r.value}>
                {r.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="From" htmlFor="usage-from">
          <input
            id="usage-from"
            type="date"
            className={inputClass}
            value={dateFrom}
            max={dateTo || undefined}
            onChange={(e) => filterBy(() => setDateFrom(e.target.value))}
          />
        </Field>
        <Field label="To" htmlFor="usage-to">
          <input
            id="usage-to"
            type="date"
            className={inputClass}
            value={dateTo}
            min={dateFrom || undefined}
            onChange={(e) => filterBy(() => setDateTo(e.target.value))}
          />
        </Field>
      </div>

      <div className="relative overflow-x-auto">
        <table className="w-full border-separate border-spacing-y-1 text-[0.81rem]">
          <thead>
            <tr>
              <th className={th}>Time</th>
              <th className={th}>Who</th>
              <th className={th}>Role</th>
              <th className={th}>Event</th>
              <th className={th}>IP address</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="*:bg-[#faf6f7] *:px-2.5 *:py-2.5 *:first:rounded-l-[1.1rem] *:last:rounded-r-[1.1rem]">
                <td className="whitespace-nowrap tabular-nums">{when.format(new Date(row.occurred_at))}</td>
                <td className="whitespace-nowrap font-bold">{row.who}</td>
                <td className="whitespace-nowrap text-slate-700">{row.role}</td>
                <td className="whitespace-nowrap">
                  <Chip tone={EVENT_CHIP[row.event].tone}>{EVENT_CHIP[row.event].label}</Chip>
                  {row.note && <span className={`ml-2 ${muted}`}>{row.note}</span>}
                </td>
                <td className="whitespace-nowrap tabular-nums text-slate-700">{row.ip_address ?? "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {(loadError || !data || rows.length === 0) && (
          <p className="py-8 text-center text-[0.86rem] text-muted">
            {loadError ?? (data ? "Nothing matches these filters." : "Loading…")}
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className={muted}>
          {data && data.total > 0
            ? `Showing ${formatNumber(firstRow + 1)} to ${formatNumber(firstRow + rows.length)} of ${formatNumber(data.total)}`
            : "Nothing to show"}
        </p>
        {data && pageCount > 1 && (
          <nav aria-label="Pages" className="flex items-center gap-2">
            <button
              type="button"
              className={iconButton}
              aria-label="Previous page"
              disabled={data.page === 1}
              onClick={() => setPage(data.page - 1)}
            >
              <Icon name="prev" />
            </button>
            <span className="text-[0.78rem] font-bold tabular-nums">
              Page {formatNumber(data.page)} of {formatNumber(pageCount)}
            </span>
            <button
              type="button"
              className={iconButton}
              aria-label="Next page"
              disabled={data.page === pageCount}
              onClick={() => setPage(data.page + 1)}
            >
              <Icon name="next" />
            </button>
          </nav>
        )}
      </div>
    </Card>
  );
}

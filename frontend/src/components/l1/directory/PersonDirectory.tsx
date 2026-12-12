"use client";

import { useEffect, useState } from "react";
import { inputClass } from "@/components/dashboard/controls";
import { Note } from "@/components/dashboard/Note";
import { Card, PillButton, muted } from "@/components/dashboard/ui";
import Link from "next/link";
import { loadScores } from "@/components/l1/performance/api";
import { PerformanceBandBadge } from "@/components/l1/performance/PerformanceBandBadge";
import type { LeaderboardRow } from "@/components/l1/performance/types";
import { loadDirectory, type DirectoryKind, type DirectoryPage } from "./api";

const th = "px-3 py-2 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";

// One read-only directory for drivers and for conductors. Being listed here is not proof that the person worked a
// particular trip: that comes only from the verified duty record in Bus & Permit Lookup.
export function PersonDirectory({ kind }: { kind: DirectoryKind }) {
  const label = kind === "driver" ? "driver" : "conductor";
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<DirectoryPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [scores, setScores] = useState<Record<number, LeaderboardRow>>({});

  useEffect(() => {
    let current = true;
    const timer = setTimeout(
      () => {
        void loadDirectory(kind, search, page).then((r) => {
          if (!current) return;
          if (r.ok) {
            setData(r.data);
            setError(null);
            // The scores come from the performance API; a failure there only leaves the score column empty.
            void loadScores(kind, r.data.items.map((p) => p.id)).then((s) => {
              if (current && s.ok) setScores(Object.fromEntries(s.data.map((row) => [row.personId, row])));
            });
          } else setError(r.message);
        });
      },
      search ? 250 : 0,
    );
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [kind, search, page]);

  const pages = data ? Math.max(1, Math.ceil(data.total / data.pageSize)) : 1;

  return (
    <Card>
      <div className="flex flex-col gap-1">
        <label htmlFor="directory-search" className="text-[0.78rem] font-bold text-ink">
          Search by name or mobile number
        </label>
        <input
          id="directory-search"
          type="search"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
            setOpen(null);
          }}
          placeholder={`Name or mobile number of a ${label}`}
          className={`${inputClass} max-w-[28rem]`}
        />
        <p className={muted}>Searching by city is not available yet: the records do not hold one.</p>
      </div>

      {error && <Note tone="alert">{error}</Note>}
      {data && data.items.length === 0 && (
        <p className={muted}>{search ? `No ${label} matches “${search}”.` : `No ${label} records.`}</p>
      )}
      {data && data.items.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[40rem] border-collapse text-[0.84rem]">
            <thead>
              <tr>
                <th className={th}>Name</th>
                <th className={th}>Mobile</th>
                <th className={th}>Score</th>
                <th className={th}>Level</th>
                <th className={th}><span className="sr-only">Details</span></th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((p) => (
                <FragmentRows key={p.id} open={open === p.id} onToggle={() => setOpen(open === p.id ? null : p.id)} person={p} label={label} score={scores[p.id]} />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && data.total > data.pageSize && (
        <div className="flex items-center justify-between">
          <span className={muted}>{data.total} records · page {page} of {pages}</span>
          <span className="flex gap-2">
            <PillButton disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</PillButton>
            <PillButton disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</PillButton>
          </span>
        </div>
      )}
    </Card>
  );
}

function FragmentRows({
  person,
  open,
  onToggle,
  label,
  score,
}: {
  person: { id: number; name: string; phone: string | null };
  open: boolean;
  onToggle: () => void;
  label: string;
  score?: LeaderboardRow;
}) {
  return (
    <>
      <tr className="border-t border-[#EEF0F3]">
        <td className="px-3 py-2 font-semibold text-ink">{person.name}</td>
        <td className="px-3 py-2">{person.phone ?? "Not recorded"}</td>
        <td className="px-3 py-2 font-extrabold tabular-nums">{score ? <>{score.score} <span className="font-semibold text-muted">/ 100</span></> : <span className="text-muted">Not available</span>}</td>
        <td className="px-3 py-2">{score ? <PerformanceBandBadge band={score.band} /> : null}</td>
        <td className="px-3 py-2 text-right">
          {score && (
            <Link href={`/l1/leaderboard/${person.id}`} className="focus-ring mr-3 text-[0.78rem] font-bold text-crimson-hover hover:underline">
              View Performance
            </Link>
          )}
          <button type="button" aria-expanded={open} onClick={onToggle} className="focus-ring cursor-pointer text-[0.78rem] font-bold text-crimson-hover hover:underline">
            {open ? "Hide details" : "View details"}
          </button>
        </td>
      </tr>
      {open && (
        <tr className="bg-[#FCECEF]/50">
          <td colSpan={5} className="px-3 py-3 text-[0.82rem]">
            <dl className="m-0 grid gap-x-8 gap-y-1 sm:grid-cols-2">
              <div><dt className={muted}>Name</dt><dd className="m-0 font-semibold">{person.name}</dd></div>
              <div><dt className={muted}>Role</dt><dd className="m-0 font-semibold capitalize">{label}</dd></div>
              <div><dt className={muted}>Mobile</dt><dd className="m-0 font-semibold">{person.phone ?? "Not recorded"}</dd></div>
            </dl>
            <p className={`${muted} mt-2`}>
              This is a directory record only. It does not show that this {label} worked any particular trip; use Bus &amp; Permit Lookup for that.
            </p>
          </td>
        </tr>
      )}
    </>
  );
}

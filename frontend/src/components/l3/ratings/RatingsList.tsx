"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Field, inputClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, Chip, PillButton, muted } from "@/components/dashboard/ui";
import type { RatedPersonType, RatingBand, RatingPage } from "../types";
import { type RatingQuery, loadRatings } from "./api";
import { BAND_LABEL, BAND_TONE, PERSON_TYPE_LABEL, num } from "./format";

const th = "whitespace-nowrap px-2.5 py-1 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";
const noFilters = { personType: "" as RatedPersonType | "", band: "" as RatingBand | "" };

// Staff ratings (UI-L3-09): every driver, conductor and staff member with a score from 0 to 100 over the last 12
// months, the lowest first. The score is worked out by the server; nothing here edits it.
export function RatingsList({ initial }: { initial?: RatingPage }) {
  const [filters, setFilters] = useState(noFilters);
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState(""); // the name, once typing has paused
  const [page, setPage] = useState(1);
  const [data, setData] = useState<RatingPage | null>(initial ?? null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(typed.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [typed]);

  const firstShown = useRef(initial !== undefined);
  useEffect(() => {
    if (firstShown.current) {
      firstShown.current = false;
      return;
    }
    let current = true;
    setLoading(true);
    void loadRatings({ ...filters, search, page } satisfies RatingQuery).then((result) => {
      if (!current) return; // a newer request has replaced this one
      setLoading(false);
      setError(result.ok ? null : result.message);
      if (result.ok) setData(result.data);
    });
    return () => {
      current = false;
    };
  }, [filters, search, page]);

  const change = (patch: Partial<typeof noFilters>) => {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(1);
  };
  const filtered = Boolean(typed || filters.personType || filters.band);
  const pages = data ? Math.max(1, Math.ceil(data.total / data.pageSize)) : 1;
  const firstRow = data ? (data.page - 1) * data.pageSize : 0;

  return (
    <Card>
      <CardHeading
        title="Staff ratings"
        subtitle="A score from 0 to 100 over the last 12 months, from decided complaints and verified commendations. One input to award decisions, not the decision."
        action={
          filtered && (
            <button
              type="button"
              className="focus-ring cursor-pointer rounded text-[0.78rem] font-bold text-crimson hover:underline"
              onClick={() => {
                setTyped("");
                change(noFilters);
              }}
            >
              Clear filters
            </button>
          )
        }
      />

      <div className="grid grid-cols-1 gap-3 min-[640px]:grid-cols-3">
        <Field label="Name" htmlFor="rating-name">
          <input id="rating-name" type="search" className={inputClass} placeholder="Search by name" value={typed} onChange={(e) => setTyped(e.target.value)} />
        </Field>
        <Field label="Role" htmlFor="rating-role">
          <select id="rating-role" className={inputClass} value={filters.personType} onChange={(e) => change({ personType: e.target.value as RatedPersonType | "" })}>
            <option value="">Everyone</option>
            {Object.entries(PERSON_TYPE_LABEL).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </Field>
        <Field label="Band" htmlFor="rating-band">
          <select id="rating-band" className={inputClass} value={filters.band} onChange={(e) => change({ band: e.target.value as RatingBand | "" })}>
            <option value="">Every band</option>
            {Object.entries(BAND_LABEL).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </Field>
      </div>

      {error && <Note tone="alert">{error}</Note>}

      <div className={`overflow-x-auto transition-opacity ${loading ? "opacity-60" : ""}`}>
        <table className="w-full min-w-[40rem] border-separate border-spacing-y-1 text-[0.81rem]">
          <thead>
            <tr>
              <th className={th}>Name</th>
              <th className={th}>Role</th>
              <th className={th}>Score</th>
              <th className={th}>Band</th>
              <th className={th}>Penalty</th>
              <th className={th}>Credits</th>
              <th className={th}>
                <span className="sr-only">Open</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {data?.items.map((r) => (
              <tr key={r.personId} className="*:bg-[#faf6f7] *:px-2.5 *:py-2.5 *:first:rounded-l-[1.1rem] *:last:rounded-r-[1.1rem]">
                <td className="font-extrabold">{r.name}</td>
                <td>{PERSON_TYPE_LABEL[r.personType]}</td>
                <td className="font-extrabold tabular-nums">{num(r.score)}</td>
                <td>
                  <Chip tone={BAND_TONE[r.band]}>{BAND_LABEL[r.band]}</Chip>
                </td>
                <td className="tabular-nums">{num(r.penalty)}</td>
                <td className="tabular-nums">{r.credits}</td>
                <td className="text-right">
                  <Link href={`/l3/ratings/${r.personId}`} className="focus-ring font-extrabold text-crimson-hover hover:underline">
                    Open
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {(!data || data.items.length === 0) && (
          <p className="py-8 text-center text-[0.86rem] text-muted">{data ? "No one matches these filters." : error ? "" : "Loading…"}</p>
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

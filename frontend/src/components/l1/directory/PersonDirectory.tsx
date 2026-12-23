"use client";

import { useEffect, useState } from "react";
import { inputClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, PillButton, muted } from "@/components/dashboard/ui";
import { api } from "@/lib/api-client";

type Page = {
  rows: { id: number; full_name: string; phone: string | null }[];
  total: number;
  page: number;
  page_size: number;
};

const th = "px-2.5 py-1 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";
const td = "bg-[#faf6f7] px-2.5 py-2.5 first:rounded-l-[0.9rem] last:rounded-r-[0.9rem]";

const COPY = {
  driver: { title: "Driver directory", people: "drivers" },
  conductor: { title: "Conductor directory", people: "conductors" },
};

// Search drivers or conductors by name or mobile number. Nothing can be changed here.
export function PersonDirectory({ type }: { type: keyof typeof COPY }) {
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const key = `${type}|${search}|${page}`;
  const [answer, setAnswer] = useState<{ key: string; page?: Page; error?: string } | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(typed.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [typed]);

  useEffect(() => {
    let current = true;
    const params = new URLSearchParams({ person_type: type, search, page: String(page) });
    void api<Page>(`/api/l1/directory?${params}`).then((result) => {
      if (!current) return;
      setAnswer(result.ok ? { key, page: result.data } : { key, error: result.message });
    });
    return () => {
      current = false;
    };
  }, [type, search, page, key]);

  const loading = answer?.key !== key;
  const data = answer?.page;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const { title, people } = COPY[type];

  return (
    <Card>
      <CardHeading title={title} subtitle={`Active ${people} on record. The administrator adds and changes them.`} />

      <label className="relative block max-w-[26rem]">
        <span className="sr-only">Search {people}</span>
        <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted">
          <Icon name="search" size={15} />
        </span>
        <input
          type="search"
          className={`${inputClass} !pl-10`}
          placeholder="Search name or mobile number"
          maxLength={100}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
        />
      </label>

      {answer?.error && <Note tone="alert">{answer.error}</Note>}

      <div className="relative overflow-x-auto">
        <table className="w-full border-separate border-spacing-y-1 text-[0.81rem]">
          <thead>
            <tr>
              <th className={th}>Name</th>
              <th className={th}>Mobile number</th>
            </tr>
          </thead>
          <tbody className={loading ? "opacity-60" : ""}>
            {data?.rows.map((person) => (
              <tr key={person.id}>
                <td className={`${td} font-bold`}>{person.full_name}</td>
                <td className={`${td} tabular-nums`}>{person.phone ?? <span className="text-muted">Not on record</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {loading && !data && <p className={muted}>Loading…</p>}
      {!loading && data?.total === 0 && <p className={muted}>No {people} match that search.</p>}

      {data && data.total > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className={muted}>
            {data.total} {people} · page {data.page} of {pages}
          </p>
          <div className="flex gap-2">
            <PillButton disabled={loading || page <= 1} onClick={() => setPage(page - 1)}>
              Previous
            </PillButton>
            <PillButton disabled={loading || page >= pages} onClick={() => setPage(page + 1)}>
              Next
            </PillButton>
          </div>
        </div>
      )}
    </Card>
  );
}

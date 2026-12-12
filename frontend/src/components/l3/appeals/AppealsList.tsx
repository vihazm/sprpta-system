"use client";

import Link from "next/link";
import { useState } from "react";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, Chip, muted } from "@/components/dashboard/ui";
import { shortDate } from "@/components/l2/format";
import { num } from "../ratings/format";
import { type AppealPage, type AppealStatus, loadAppeals } from "./api";

const TABS: { value: AppealStatus | ""; label: string }[] = [
  { value: "open", label: "Open" },
  { value: "resolved", label: "Resolved" },
  { value: "", label: "All" },
];

// Rating appeals (UI-L3-10): the ones Level 3 recorded, open ones first by default. Each opens on its own page,
// where it is resolved.
export function AppealsList({ initial }: { initial: AppealPage }) {
  const [status, setStatus] = useState<AppealStatus | "">("open");
  const [data, setData] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function show(next: AppealStatus | "") {
    setStatus(next);
    setLoading(true);
    const result = await loadAppeals(next || undefined);
    setLoading(false);
    setError(result.ok ? null : result.message);
    if (result.ok) setData(result.data);
  }

  return (
    <Card>
      <CardHeading
        title="Rating appeals"
        subtitle="Open a person's rating to record an appeal. Resolving one can correct the outcome of a complaint or move it to the right person."
      />
      <div role="group" aria-label="Show" className="flex flex-wrap gap-2">
        {TABS.map((t) => (
          <button
            key={t.label}
            type="button"
            aria-pressed={status === t.value}
            onClick={() => show(t.value)}
            className={`focus-ring cursor-pointer rounded-full border-[1.5px] px-3.5 py-1.5 text-[0.78rem] font-bold transition-colors ${
              status === t.value ? "border-crimson bg-crimson text-white" : "border-[#E5E7EB] bg-white text-slate-ink hover:border-crimson"
            }`}
          >
            {t.label}
            {t.value === "open" && ` (${data.open})`}
          </button>
        ))}
      </div>

      {error && <Note tone="alert">{error}</Note>}
      {data.items.length === 0 && !error && <Note>No appeal to show.</Note>}

      <ul className={`m-0 flex list-none flex-col p-0 transition-opacity ${loading ? "opacity-60" : ""}`}>
        {data.items.map((a) => (
          <li key={a.id} className="border-t border-[#f1ebed] py-3 first:border-t-0 first:pt-0">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Link href={`/l3/appeals/${a.id}`} className="focus-ring text-[0.9rem] font-extrabold text-crimson-hover hover:underline">
                {a.personName} · {a.reference ?? "About the rating"}
              </Link>
              <Chip tone={a.status === "open" ? "warn" : "ok"}>{a.status === "open" ? "Open" : "Resolved"}</Chip>
            </div>
            <p className="mt-1 text-[0.84rem]">{a.reason}</p>
            <p className={`mt-1 ${muted}`}>
              Recorded by {a.recordedBy} on {shortDate(a.lodgedAt)}
              {a.status === "resolved" && a.scoreBefore !== null && a.scoreAfter !== null && ` · score ${num(a.scoreBefore)} to ${num(a.scoreAfter)}`}
            </p>
          </li>
        ))}
      </ul>
    </Card>
  );
}

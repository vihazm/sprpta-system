"use client";

import { useState } from "react";
import { Field, inputClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { BAND_LABEL, PERIODS, SORT_LABEL, type PeriodValue } from "./format";
import type { LeaderboardQuery, PerformanceBand, PerformanceSort } from "./types";

export type FilterState = Pick<LeaderboardQuery, "search" | "area" | "band" | "sort" | "startDate" | "endDate"> & { period: PeriodValue };

export const NO_FILTERS: FilterState = { search: "", area: "", band: "", sort: "rank", startDate: "", endDate: "", period: "all" };

// The toolbar above the table: search, area, level, sort and period, with the custom dates in an expandable.
export function PerformanceFilters({
  value,
  areas,
  onChange,
  onClear,
}: {
  value: FilterState;
  areas: { id: number; name: string }[];
  onChange: (patch: Partial<FilterState>) => void;
  onClear: () => void;
}) {
  const [open, setOpen] = useState(false);
  const active = value.search || value.area || value.band || value.sort !== "rank" || value.period !== "all";
  return (
    <div className="flex flex-col gap-3" role="search">
      <div className="grid grid-cols-1 gap-3 min-[640px]:grid-cols-2 min-[1100px]:grid-cols-5">
        <Field label="Search" htmlFor="perf-search">
          <input
            id="perf-search"
            type="search"
            className={inputClass}
            placeholder="Name or registration ID"
            value={value.search}
            maxLength={120}
            onChange={(e) => onChange({ search: e.target.value })}
          />
        </Field>
        <Field label="Area" htmlFor="perf-area">
          <select id="perf-area" className={inputClass} value={value.area} onChange={(e) => onChange({ area: e.target.value })}>
            <option value="">All areas</option>
            {areas.map((a) => (
              <option key={a.id} value={a.id}>{a.name}</option>
            ))}
          </select>
        </Field>
        <Field label="Performance level" htmlFor="perf-level">
          <select id="perf-level" className={inputClass} value={value.band} onChange={(e) => onChange({ band: e.target.value as PerformanceBand | "" })}>
            <option value="">All levels</option>
            {Object.entries(BAND_LABEL).map(([k, label]) => (
              <option key={k} value={k}>{label}</option>
            ))}
          </select>
        </Field>
        <Field label="Sort by" htmlFor="perf-sort">
          <select id="perf-sort" className={inputClass} value={value.sort} onChange={(e) => onChange({ sort: e.target.value as PerformanceSort })}>
            {Object.entries(SORT_LABEL).map(([k, label]) => (
              <option key={k} value={k}>{label}</option>
            ))}
          </select>
        </Field>
        <Field label="Report period" htmlFor="perf-period">
          <select id="perf-period" className={inputClass} value={value.period} onChange={(e) => onChange({ period: e.target.value as PeriodValue })}>
            {PERIODS.map((p) => (
              <option key={p.value} value={p.value}>{p.label}</option>
            ))}
          </select>
        </Field>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          aria-expanded={open}
          aria-controls="perf-advanced"
          className="focus-ring inline-flex cursor-pointer items-center gap-1.5 rounded text-[0.78rem] font-bold text-[#790017] hover:underline"
          onClick={() => setOpen((o) => !o)}
        >
          <span aria-hidden="true" className={`inline-flex transition-transform ${open ? "rotate-90" : ""}`}><Icon name="next" size={11} /></span>
          Advanced filters
        </button>
        {active && (
          <button type="button" className="focus-ring cursor-pointer rounded text-[0.78rem] font-bold text-[#A50922] hover:underline" onClick={onClear}>
            Clear Filters
          </button>
        )}
      </div>

      {open && (
        <div id="perf-advanced" className="grid grid-cols-1 gap-3 rounded-[1.1rem] bg-[#F6F7F9] p-4 min-[640px]:grid-cols-2">
          <Field label="From (custom period)" htmlFor="perf-from">
            <input id="perf-from" type="date" className={inputClass} value={value.startDate} max={value.endDate || undefined} onChange={(e) => onChange({ period: "custom", startDate: e.target.value })} />
          </Field>
          <Field label="To (custom period)" htmlFor="perf-to">
            <input id="perf-to" type="date" className={inputClass} value={value.endDate} min={value.startDate || undefined} onChange={(e) => onChange({ period: "custom", endDate: e.target.value })} />
          </Field>
          <p className="m-0 text-[0.75rem] text-muted min-[640px]:col-span-2">
            The period changes the complaint counts in this report only. The official score and rank always use the whole policy period.
          </p>
        </div>
      )}
    </div>
  );
}

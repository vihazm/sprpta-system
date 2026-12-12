"use client";

import { useEffect, useMemo, useState } from "react";
import { Card, CardHeading } from "@/components/dashboard/ui";
import { DEFAULT_QUERY } from "./api";
import { periodRange } from "./format";
import { NO_FILTERS, PerformanceFilters, type FilterState } from "./PerformanceFilters";
import { PerformanceOverviewCards } from "./PerformanceOverviewCards";
import { PerformancePolicyExplanation } from "./PerformancePolicyExplanation";
import { PerformanceTable } from "./PerformanceTable";
import type { LeaderboardPage, LeaderboardQuery, PerformanceOverview, PerformanceRole } from "./types";
import { useLeaderboard } from "./useLeaderboard";

const TABS: { role: PerformanceRole; label: string }[] = [
  { role: "driver", label: "Drivers" },
  { role: "conductor", label: "Conductors" },
];

// Performance Leaderboard (Level 1, read-only). The tabs keep drivers and conductors apart: they are ranked and
// scored independently. Filtering, sorting and paging happen on the server.
export function PerformanceLeaderboardPage({ overview, initial, role: startRole = "driver" }: { overview?: PerformanceOverview; initial?: LeaderboardPage; role?: PerformanceRole }) {
  const [role, setRole] = useState<PerformanceRole>(startRole);
  const [filters, setFilters] = useState<FilterState>(NO_FILTERS);
  const [search, setSearch] = useState(""); // the typed text once typing has paused
  const [page, setPage] = useState(1);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(filters.search.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [filters.search]);

  const query = useMemo<LeaderboardQuery>(() => {
    const preset = periodRange(filters.period, new Date());
    const custom = filters.period === "custom";
    return {
      ...DEFAULT_QUERY,
      role,
      search,
      area: filters.area,
      band: filters.band,
      sort: filters.sort,
      page,
      startDate: custom ? filters.startDate : preset.startDate,
      endDate: custom ? filters.endDate : preset.endDate,
    };
  }, [role, search, filters.area, filters.band, filters.sort, filters.period, filters.startDate, filters.endDate, page]);

  const first = useMemo(() => (initial ? { query: { ...DEFAULT_QUERY, role: startRole }, data: initial } : undefined), [initial, startRole]);
  const { data, error, loading, reload } = useLeaderboard(query, first);

  const change = (patch: Partial<FilterState>) => {
    setFilters((f) => ({ ...f, ...patch }));
    if (!("search" in patch)) setPage(1);
  };
  const filtered = Boolean(search || filters.area || filters.band || filters.period !== "all");

  return (
    <div className="flex flex-col gap-4">
      <PerformanceOverviewCards overview={overview} />

      <Card>
        <CardHeading
          title="Rankings"
          subtitle={
            data
              ? `Policy version ${data.policyVersion}, counted from ${new Date(data.periodStart).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" })}. Equal scores share a rank.`
              : "Scores come from confirmed complaint outcomes."
          }
        />
        <div role="tablist" aria-label="Role" className="flex gap-1 self-start rounded-full bg-[#F6F7F9] p-1">
          {TABS.map((t) => (
            <button
              key={t.role}
              type="button"
              role="tab"
              id={`perf-tab-${t.role}`}
              aria-selected={role === t.role}
              aria-controls="perf-panel"
              className={`focus-ring cursor-pointer rounded-full px-5 py-2 text-[0.84rem] font-bold transition-colors ${role === t.role ? "bg-[#A50922] text-white" : "text-[#202631] hover:bg-white"}`}
              onClick={() => {
                setRole(t.role);
                setPage(1);
              }}
            >
              {t.label}
            </button>
          ))}
        </div>

        <PerformanceFilters
          value={filters}
          areas={overview?.areas ?? []}
          onChange={change}
          onClear={() => {
            setFilters(NO_FILTERS);
            setSearch("");
            setPage(1);
          }}
        />

        <div id="perf-panel" role="tabpanel" aria-labelledby={`perf-tab-${role}`}>
          <PerformanceTable data={data} loading={loading} error={error} filtered={filtered} onRetry={reload} onPage={setPage} />
        </div>
      </Card>

      <PerformancePolicyExplanation policy={overview?.policy} />
    </div>
  );
}

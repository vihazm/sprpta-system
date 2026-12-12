import Link from "next/link";
import { Icon } from "@/components/dashboard/icons";
import { PillButton, muted } from "@/components/dashboard/ui";
import { Skeleton } from "@/components/portal/Skeleton";
import { PerformanceBandBadge } from "./PerformanceBandBadge";
import { PerformanceScoreBar } from "./PerformanceScoreBar";
import type { LeaderboardPage } from "./types";

const th = "whitespace-nowrap px-2.5 py-1 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";

// The ranked list. Equal scores share a rank. A person with little complaint history is marked as such rather than
// praised or blamed on a handful of cases.
export function PerformanceTable({
  data,
  loading,
  error,
  filtered,
  onRetry,
  onPage,
}: {
  data: LeaderboardPage | undefined;
  loading: boolean;
  error: string | null;
  filtered: boolean;
  onRetry: () => void;
  onPage: (page: number) => void;
}) {
  const pages = data ? Math.max(1, Math.ceil(data.total / data.pageSize)) : 1;
  const first = data ? (data.page - 1) * data.pageSize : 0;

  return (
    <div className="flex flex-col gap-3">
      {error && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-[1rem] bg-red-50 p-3 text-[0.84rem] text-red-800">
          <span>{error}</span>
          <PillButton onClick={onRetry}>Try again</PillButton>
        </div>
      )}
      <div className={`overflow-x-auto transition-opacity ${loading && data ? "opacity-60" : ""}`} aria-busy={loading}>
        <table className="w-full min-w-[62rem] border-separate border-spacing-y-1 text-[0.81rem]">
          <thead>
            <tr>
              <th className={th}>Rank</th>
              <th className={th}>Name</th>
              <th className={th}>Registration ID</th>
              <th className={th}>Received Complaints</th>
              <th className={th}>Confirmed Violations</th>
              <th className={th}>Points Deducted</th>
              <th className={th}>Performance Score</th>
              <th className={th}>Performance Level</th>
              <th className={th}><span className="sr-only">Details</span></th>
            </tr>
          </thead>
          <tbody>
            {!data &&
              !error &&
              Array.from({ length: 6 }, (_, i) => (
                <tr key={i}>
                  <td colSpan={9}><Skeleton className="h-12 w-full !rounded-[1rem]" /></td>
                </tr>
              ))}
            {data?.items.map((r) => (
              <tr key={r.personId} className="*:bg-[#F6F7F9] *:px-2.5 *:py-2.5 *:first:rounded-l-[1.1rem] *:last:rounded-r-[1.1rem]">
                <td className="font-extrabold tabular-nums text-[#202631]">{r.rank}</td>
                <td>
                  <p className="m-0 font-extrabold text-[#202631]">{r.name}</p>
                  <p className="m-0 text-[0.72rem] text-muted">
                    {r.area ?? "Area not recorded"}
                    {r.limitedHistory && <span className="ml-1.5 font-bold text-[#790017]">· Limited history</span>}
                  </p>
                </td>
                <td className="tabular-nums">{r.registrationId ?? "–"}</td>
                <td className="tabular-nums">{r.receivedComplaints}</td>
                <td className="tabular-nums">{r.confirmedViolations}</td>
                <td className="tabular-nums">{r.pointsDeducted > 0 ? `−${r.pointsDeducted}` : "0"}</td>
                <td><PerformanceScoreBar score={r.score} band={r.band} compact showLevel={false} /></td>
                <td><PerformanceBandBadge band={r.band} /></td>
                <td className="text-right">
                  <Link href={`/l1/leaderboard/${r.personId}`} className="focus-ring whitespace-nowrap font-extrabold text-[#A50922] hover:text-[#790017] hover:underline">
                    View Details
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {data && data.items.length === 0 && (
          <p className="py-8 text-center text-[0.86rem] text-muted">
            {filtered ? "No one matches these filters. Clear the filters to see everyone." : "No registered personnel to show yet."}
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E9ECF0] pt-3">
        <p className={muted}>{data && data.total > 0 ? `Showing ${first + 1} to ${first + data.items.length} of ${data.total}.` : "Nothing to show"}</p>
        {data && pages > 1 && (
          <div className="flex gap-2">
            <PillButton disabled={data.page === 1} onClick={() => onPage(data.page - 1)}>
              <Icon name="prev" size={12} />
              Previous
            </PillButton>
            <PillButton disabled={data.page === pages} onClick={() => onPage(data.page + 1)}>
              Next
              <Icon name="next" size={12} />
            </PillButton>
          </div>
        )}
      </div>
    </div>
  );
}

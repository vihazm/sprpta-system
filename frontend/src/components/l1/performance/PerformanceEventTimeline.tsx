import Link from "next/link";
import { Icon } from "@/components/dashboard/icons";
import { PillButton, muted } from "@/components/dashboard/ui";
import { complaintHref, day, when } from "./format";
import type { HistoryEvent, HistoryPage, HistoryStatus } from "./types";

const th = "whitespace-nowrap px-2.5 py-1 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";

const STATUS: Record<HistoryStatus, { label: string; style: string }> = {
  applied: { label: "Applied", style: "bg-slate-100 text-[#202631]" },
  reversed: { label: "Reversed later", style: "bg-amber-50 text-amber-900" },
  reversal: { label: "Reversal", style: "bg-emerald-50 text-emerald-800" },
  pending_attribution: { label: "Pending attribution", style: "bg-red-50 text-[#790017]" },
  attributed: { label: "Attributed to a person", style: "bg-slate-100 text-[#202631]" },
};

function points(e: HistoryEvent) {
  if (e.points === 0) return "0";
  return e.points > 0 ? `−${e.points}` : `+${-e.points}`; // a deduction lowers the score, a reversal gives it back
}

// Every ledger entry for the person, newest first, reversals included: nothing is deleted, only reversed.
export function PerformanceEventTimeline({
  data,
  loading,
  error,
  onPage,
  onRetry,
}: {
  data: HistoryPage | undefined;
  loading: boolean;
  error: string | null;
  onPage: (page: number) => void;
  onRetry: () => void;
}) {
  const pages = data ? Math.max(1, Math.ceil(data.total / data.pageSize)) : 1;
  return (
    <div className="flex flex-col gap-3">
      {error && (
        <div role="alert" className="flex items-center justify-between gap-3 rounded-[1rem] bg-red-50 p-3 text-[0.84rem] text-red-800">
          <span>{error}</span>
          <PillButton onClick={onRetry}>Try again</PillButton>
        </div>
      )}
      <div className={`overflow-x-auto ${loading && data ? "opacity-60" : ""}`} aria-busy={loading}>
        <table className="w-full min-w-[40rem] border-separate border-spacing-y-1 text-[0.81rem]">
          <thead>
            <tr>
              <th className={th}>Decision date</th>
              <th className={th}>Event</th>
              <th className={th}>Complaint</th>
              <th className={th}>Score change</th>
              <th className={th}>Status</th>
            </tr>
          </thead>
          <tbody>
            {data?.items.map((e) => (
              <tr key={e.id} className="*:bg-[#F6F7F9] *:px-2.5 *:py-2 *:first:rounded-l-[1rem] *:last:rounded-r-[1rem] align-top">
                <td className="whitespace-nowrap">
                  <p className="m-0 font-semibold text-[#202631]">{day(e.effectiveAt)}</p>
                  <p className="m-0 text-[0.7rem] text-muted">Recorded {when(e.recordedAt)}</p>
                </td>
                <td>
                  <p className="m-0 font-bold text-[#202631]">{e.label}</p>
                  {e.reason && <p className="m-0 text-[0.72rem] text-muted">{e.reason}</p>}
                  {e.reversalOfEventId && <p className="m-0 text-[0.72rem] text-muted">Reverses event #{e.reversalOfEventId}</p>}
                </td>
                <td className="whitespace-nowrap">
                  {e.complaintReference ?? `#${e.complaintId}`}
                  {complaintHref && (
                    <Link href={complaintHref(e.complaintId)} className="focus-ring ml-2 font-bold text-[#A50922] hover:underline">
                      View Complaint
                    </Link>
                  )}
                </td>
                <td className="font-extrabold tabular-nums">{points(e)}</td>
                <td>
                  <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-1 text-[0.7rem] font-bold ${STATUS[e.status].style}`}>{STATUS[e.status].label}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {data && data.items.length === 0 && <p className="py-6 text-center text-[0.86rem] text-muted">No performance events yet. The score stays at its starting value until a complaint outcome is approved.</p>}
        {!data && !error && <p className="py-6 text-center text-[0.86rem] text-muted">Loading history…</p>}
      </div>
      {data && pages > 1 && (
        <div className="flex items-center justify-between gap-3">
          <p className={muted}>Page {data.page} of {pages}</p>
          <div className="flex gap-2">
            <PillButton disabled={data.page === 1} onClick={() => onPage(data.page - 1)}><Icon name="prev" size={12} />Previous</PillButton>
            <PillButton disabled={data.page === pages} onClick={() => onPage(data.page + 1)}>Next<Icon name="next" size={12} /></PillButton>
          </div>
        </div>
      )}
    </div>
  );
}

import { Donut } from "@/components/dashboard/Donut";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading } from "@/components/dashboard/ui";
import { statusName } from "@/components/admin/complaint-status";

const STATUS_COLOR: Record<string, string> = {
  incomplete: "#94a3b8",
  forwarded: "#64748b",
  under_review: "#0ea5e9",
  awaiting_implementation: "#C8102E",
  done_awaiting_approval: "#1f9d63",
  escalated: "#d9a30b",
  closed: "#4b5563",
  rejected: "#cbd5e1",
};

// Every registered case in the system by status, and how many are past a time target.
export function StatusOverview({
  counts,
  overdueAtLevel2,
  className = "",
}: {
  counts: Record<string, number>;
  overdueAtLevel2: number;
  className?: string;
}) {
  const segments = Object.entries(STATUS_COLOR)
    .map(([status, color]) => ({ label: statusName(status), value: counts[status] ?? 0, color }))
    .filter((s) => s.value > 0);

  return (
    <Card className={className}>
      <CardHeading title="Where cases stand" subtitle="All registered cases, all areas" />
      {segments.length > 0 ? <Donut segments={segments} centerLabel="cases" size="8.5rem" /> : <Note>No case has been registered yet.</Note>}
      <Note tone={counts.overdue > 0 ? "alert" : "good"} className="mt-auto">
        {counts.overdue > 0 ? (
          <>
            <b className="font-extrabold">{counts.overdue} cases</b> are past their time target. This is an alert only,
            nothing happens automatically. {overdueAtLevel2} sit at Level 2.
          </>
        ) : (
          "No case is past its time target."
        )}
      </Note>
    </Card>
  );
}

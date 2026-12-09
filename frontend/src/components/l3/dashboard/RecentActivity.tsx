import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, PillLink } from "@/components/dashboard/ui";
import { dayMonthTime, historyText } from "@/components/l2/format";
import type { Activity } from "../types";

// The latest entries of the audit trail, newest first. Entries are added by the system only.
export function RecentActivity({ activity, className = "" }: { activity: Activity[]; className?: string }) {
  return (
    <Card className={className}>
      <CardHeading
        title="Recent activity"
        subtitle="From the audit trail · read-only"
        action={<PillLink href="/l3/audit">Open audit trail</PillLink>}
      />
      {activity.length === 0 && <Note>Nothing has been recorded yet.</Note>}
      <ul className="m-0 flex list-none flex-col p-0">
        {activity.map((a, i) => (
          <li
            key={`${a.occurredAt}-${i}`}
            className="grid grid-cols-[8rem_9rem_minmax(0,1fr)] items-baseline gap-3 border-t border-[#f1ebed] py-2.5 text-[0.78rem] first:border-t-0 first:pt-0"
          >
            <span className="font-semibold tabular-nums text-muted">{dayMonthTime(a.occurredAt)}</span>
            <span className="truncate font-extrabold">{a.actor ?? (a.role === "cp" ? "Complainant" : "System")}</span>
            <span className="text-slate-700">
              {historyText(a)} {a.reference && <b className="font-extrabold text-crimson-hover">{a.reference}</b>}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

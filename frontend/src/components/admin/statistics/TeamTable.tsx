import { Card, CardHeading, Chip, muted } from "@/components/dashboard/ui";
import type { Team } from "./api";

const th = "px-2.5 py-1 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";

// How each team is doing. The client has not said what a team is, so for now it is an area.
export function TeamTable({ teams, className = "" }: { teams: Team[]; className?: string }) {
  return (
    <Card className={className}>
      <CardHeading title="Teams" subtitle="One row per area, for the complaints in the chosen period" />
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-y-1 text-[0.81rem]">
          <thead>
            <tr>
              <th className={th}>Team</th>
              <th className={th}>Complaints</th>
              <th className={th}>Closed</th>
              <th className={th}>Overdue now</th>
              <th className={th}>Decided on time</th>
            </tr>
          </thead>
          <tbody>
            {teams.map((t) => (
              <tr key={t.area} className="*:px-2.5 *:py-2.5 *:first:rounded-l-[1.1rem] *:last:rounded-r-[1.1rem] odd:*:bg-[#f7f4f5]">
                <td className="font-extrabold">{t.area}</td>
                <td className="tabular-nums">{t.total}</td>
                <td className="tabular-nums">{t.closed}</td>
                <td>{t.overdue > 0 ? <Chip tone="crit">{t.overdue}</Chip> : <span className={muted}>0</span>}</td>
                <td>
                  {t.decided === 0 ? (
                    <span className={muted}>None decided yet</span>
                  ) : (
                    <span className="tabular-nums">
                      {Math.round((t.decidedOnTime / t.decided) * 100)}% <span className={muted}>({t.decidedOnTime} of {t.decided})</span>
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

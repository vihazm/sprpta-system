import Link from "next/link";
import { Note } from "@/components/dashboard/Note";
import { SeverityChip } from "@/components/dashboard/severity";
import { Card, CardHeading, Chip, LinkButton, muted } from "@/components/dashboard/ui";
import { dueText } from "@/components/l2/format";
import type { EscalatedCase } from "../types";

// Cases past a time target anywhere in the system, most overdue first. Only the ones escalated to Level 3 open: the
// others are with their area officer. Overdue is only a flag: nothing happens automatically.
export function OverdueCases({ cases, total, className = "" }: { cases: EscalatedCase[]; total: number; className?: string }) {
  return (
    <Card className={className}>
      <CardHeading
        title="Overdue alerts"
        subtitle="System-wide. Nothing happens automatically."
        action={total > 0 && <Chip tone="crit">{total} overdue</Chip>}
      />
      {cases.length === 0 && <Note tone="good">No case is past its time target.</Note>}
      <ul className="m-0 flex list-none flex-col p-0">
        {cases.map((c) => {
          const content = (
            <>
              <b className="w-[10.5rem] flex-none text-[0.75rem] font-extrabold text-crimson-hover">{c.reference}</b>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[0.81rem] font-bold">{c.subject ?? "No subject"}</span>
                <span className={muted}>
                  {c.area ?? "No area"} · {c.openable ? "With Level 3" : "With the area officer"}
                </span>
              </span>
              <SeverityChip severity={c.severity} />
              <span suppressHydrationWarning className="w-[7rem] flex-none text-right text-[0.75rem] font-extrabold text-red-800">
                {dueText(c)}
              </span>
            </>
          );
          return (
            <li key={c.id} className="border-t border-[#f1ebed] first:border-t-0">
              {c.openable ? (
                <Link href={`/l3/cases/${c.id}`} className="focus-ring -mx-2 flex items-center gap-3 rounded-xl px-2 py-2.5 hover:bg-[#f7f4f5]">
                  {content}
                </Link>
              ) : (
                <div className="-mx-2 flex items-center gap-3 px-2 py-2.5">{content}</div>
              )}
            </li>
          );
        })}
      </ul>
      {total > cases.length && (
        <div className="self-end">
          <LinkButton href="/l3/escalated?view=overdue">Escalated cases that are overdue</LinkButton>
        </div>
      )}
    </Card>
  );
}

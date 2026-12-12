import { Note } from "@/components/dashboard/Note";
import { OverdueBadge } from "@/components/dashboard/OverdueBadge";
import { SeverityChip } from "@/components/dashboard/severity";
import { Card, CardHeading, LinkButton, PillLink, muted } from "@/components/dashboard/ui";
import { dayMonth } from "@/components/l2/format";
import type { EscalatedCase } from "../types";

// The cases Level 2 could not resolve and that are waiting for Level 3, most urgent first. The reason is always shown.
export function EscalatedToMe({ cases, total, className = "" }: { cases: EscalatedCase[]; total: number; className?: string }) {
  return (
    <Card className={className}>
      <CardHeading
        title="Escalated to me"
        subtitle="Waiting for your decision · the officer's reason is always shown"
        action={total > cases.length && <LinkButton href="/l3/escalated?view=waiting">See all {total}</LinkButton>}
      />
      {cases.length === 0 && <Note tone="good">No escalated case is waiting for your decision.</Note>}
      <ul className="m-0 flex list-none flex-col gap-3 p-0">
        {cases.map((c) => (
          <li key={c.id} className="flex flex-col gap-2 rounded-[1.4rem] bg-[#f7f4f5] px-[1.1rem] py-4">
            <div className="flex flex-wrap items-center gap-2.5">
              <b className="text-[0.81rem] font-extrabold text-crimson-hover">{c.reference}</b>
              <SeverityChip severity={c.severity} />
              {c.overdue && <OverdueBadge />}
              <span className={`${muted} ml-auto`}>Escalated {dayMonth(c.escalatedAt)}</span>
            </div>
            <p className="text-[0.94rem] font-extrabold">{c.subject ?? "No subject"}</p>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="min-w-[16rem] flex-1 text-[0.81rem] leading-[1.45]">
                <b className="font-extrabold">Why escalated:</b> {c.reason}{" "}
                <span className={muted}>
                  · {c.escalatedBy}
                  {c.area && `, ${c.area}`}
                </span>
              </p>
              <PillLink href={`/l3/cases/${c.id}`} primary>
                Decide
              </PillLink>
            </div>
          </li>
        ))}
      </ul>
      <Note>
        You follow the same steps as Level 2: decision, solution document, then approval once the implementing staff
        mark it done. A case cannot be sent back to Level 1 or reassigned.
      </Note>
    </Card>
  );
}

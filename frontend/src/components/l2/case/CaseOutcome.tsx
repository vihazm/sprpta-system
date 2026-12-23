"use client";

import { useState } from "react";
import { ConfirmDialog } from "@/components/dashboard/ConfirmDialog";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, PillButton, muted } from "@/components/dashboard/ui";
import { notify } from "@/lib/notify";
import { approveCase, solutionDocumentUrl } from "../api";
import { ACTION_LABEL, dateTime, OUTCOME_LABEL } from "../format";
import type { CaseDetail, Level } from "../types";

/** Why Level 2 escalated the case, and who did it. */
export function EscalationReason({ c, level }: { c: CaseDetail; level: Level }) {
  if (!c.escalation) return null;
  return (
    <Card>
      <CardHeading title="Escalated to Level 3" subtitle={`By ${c.escalation.escalatedBy} · ${dateTime(c.escalation.escalatedAt)}`} />
      <p className="whitespace-pre-line text-[0.86rem] leading-[1.6]">
        <b className="font-extrabold">Reason.</b> {c.escalation.reason}
      </p>
      {level === "l2" && c.status === "escalated" && <Note>Level 3 decides this case now. It is read-only for you.</Note>}
    </Card>
  );
}

// What happened to a case that is past the decision step. Read-only. An escalated case shows the escalation and,
// once Level 3 has decided it, Level 3's decision and solution document as well.
export function CaseOutcome({ c, level, onChange }: { c: CaseDetail; level: Level; onChange: (c: CaseDetail) => void }) {
  const decision = c.decision;
  const document = c.solutionDocument;
  const work = c.implementation;
  const [approving, setApproving] = useState(false);
  const [busy, setBusy] = useState(false);

  async function approve() {
    setBusy(true);
    const result = await approveCase(c.id, level);
    setBusy(false);
    setApproving(false);
    if (!result.ok) return notify.error("Could not approve the case", result.message);
    onChange(result.data);
    notify.success("Case closed", `${c.reference} is approved and closed.`);
  }

  return (
    <>
      <EscalationReason c={c} level={level} />

      {(decision || document) && (
        <Card>
          <CardHeading
            title={c.escalation ? "Level 3 decision and solution" : "Decision and solution"}
            subtitle={decision ? `Decided by ${decision.decidedBy} · ${dateTime(decision.decidedAt)}` : undefined}
          />
          {decision && (
            <dl className="m-0 grid grid-cols-2 gap-x-4 gap-y-3 rounded-[1.25rem] bg-[#f7f4f5] p-4">
              <div>
                <dt className="text-[0.69rem] font-bold text-muted">Action</dt>
                <dd className="m-0 mt-0.5 text-[0.81rem] font-extrabold">{ACTION_LABEL[decision.action]}</dd>
              </div>
              <div>
                <dt className="text-[0.69rem] font-bold text-muted">Outcome</dt>
                <dd className="m-0 mt-0.5 text-[0.81rem] font-extrabold">{OUTCOME_LABEL[decision.outcome]}</dd>
              </div>
              <div className="col-span-2">
                <dt className="text-[0.69rem] font-bold text-muted">Reasoning</dt>
                <dd className="m-0 mt-0.5 whitespace-pre-line text-[0.84rem] leading-[1.55]">{decision.reasoning}</dd>
              </div>
            </dl>
          )}

          {document && (
            <div className="flex flex-wrap items-center gap-3.5 rounded-[1.25rem] border-[1.5px] border-dashed border-[#e3c5cb] px-4 py-3.5">
              <span className="flex size-[2.3rem] flex-none items-center justify-center rounded-xl bg-field text-slate-600">
                <Icon name="file" size={18} />
              </span>
              <div className="min-w-[14rem] flex-1">
                <p className="text-[0.84rem] font-extrabold">Solution document (PDF)</p>
                <p className={muted}>
                  Created by {document.generatedBy} · {dateTime(document.generatedAt)}
                </p>
                {document.details && <p className="mt-1 whitespace-pre-line text-[0.81rem]">{document.details}</p>}
              </div>
              <a
                href={solutionDocumentUrl(c.id, level)}
                target="_blank"
                rel="noopener"
                className="focus-ring inline-flex h-[2.1rem] items-center gap-[0.45rem] rounded-full border-[1.5px] border-crimson bg-crimson px-[0.95rem] text-[0.78rem] font-bold text-white transition-colors hover:bg-crimson-hover"
              >
                <Icon name="download" size={13} />
                Open PDF
              </a>
            </div>
          )}

          {c.status === "awaiting_implementation" && (
            <Note>Waiting for the implementing staff to carry out the solution and mark the case as done.</Note>
          )}
          {work && (
            <div className="rounded-[1.25rem] bg-[#f7f4f5] p-4">
              <p className="text-[0.84rem] font-extrabold">Carried out by {work.doneBy}</p>
              <p className={muted}>{dateTime(work.doneAt)}</p>
              <p className="mt-1.5 whitespace-pre-line text-[0.84rem] leading-[1.55]">{work.note}</p>
              {work.approvedAt && (
                <p className={`mt-2 ${muted}`}>
                  Approved by {work.approvedBy} · {dateTime(work.approvedAt)}
                </p>
              )}
            </div>
          )}
          {c.status === "done_awaiting_approval" && level === "l2" && c.escalation && (
            <Note>The implementing staff marked the work as done. The Chairman approves it, since this case was escalated.</Note>
          )}
          {c.status === "done_awaiting_approval" && !(level === "l2" && c.escalation) && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <Note tone="good">
                The implementing staff marked the work as done. Check it, including any photos in the case files, then
                approve to close the case.
              </Note>
              <PillButton primary onClick={() => setApproving(true)}>
                Approve and close
              </PillButton>
            </div>
          )}
          {c.status === "closed" && <Note>This case is closed. A closed case is never reopened.</Note>}
        </Card>
      )}
      {approving && (
        <ConfirmDialog
          title={`Approve ${c.reference}?`}
          confirmLabel="Approve and close"
          busy={busy}
          onConfirm={() => void approve()}
          onCancel={() => setApproving(false)}
        >
          The case becomes Closed and the complainant gets the thank-you message. A closed case is never reopened.
        </ConfirmDialog>
      )}
    </>
  );
}

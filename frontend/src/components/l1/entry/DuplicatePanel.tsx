"use client";

import Link from "next/link";
import { Icon } from "@/components/dashboard/icons";
import { PillButton } from "@/components/dashboard/ui";
import type { DuplicateCandidate, DuplicateChoice } from "./types";

const STATUS_LABEL: Record<string, string> = {
  draft: "Draft",
  incomplete: "Incomplete",
  submitted: "Waiting for check",
  forwarded: "Forwarded",
  under_review: "Under investigation",
  decided: "Decision made",
  escalated: "Escalated",
  done: "Done",
  closed: "Closed",
  rejected: "Rejected",
};

const day = (value: string | null) => (value ? value : "not recorded");

// Possible duplicates of the complaint being entered (UC-L1-03). Nothing is merged, rejected or deleted: the officer
// chooses for each one, and the choice goes to the audit history. A report from another passenger can be extra evidence.
export function DuplicatePanel({
  candidates,
  onChoose,
}: {
  candidates: DuplicateCandidate[];
  onChoose: (candidateId: number, choice: DuplicateChoice) => void;
}) {
  if (candidates.length === 0) return null;

  return (
    <div className="flex flex-col gap-3" aria-label="Possible duplicate complaints">
      {candidates.map((candidate) => {
        const picked = candidate.choice;
        return (
          <section
            key={candidate.id}
            role="alert"
            className="flex flex-col gap-3 rounded-[1.25rem] border border-amber-300 bg-amber-50 px-4 py-3.5 text-amber-950"
          >
            <p className="m-0 inline-flex items-center gap-2 text-[0.88rem] font-extrabold">
              <Icon name="warning" size={16} />
              Potential Duplicate Complaint Detected
              {!candidate.mustDecide && <span className="font-semibold">(a weaker match, optional)</span>}
            </p>
            <dl className="m-0 grid gap-x-6 gap-y-1 text-[0.8rem] sm:grid-cols-2">
              <div>
                <dt className="inline font-semibold">Existing Complaint ID: </dt>
                <dd className="inline font-extrabold">{candidate.reference}</dd>
              </div>
              <div>
                <dt className="inline font-semibold">Incident Date: </dt>
                <dd className="inline">{day(candidate.incidentDate)}</dd>
              </div>
              <div>
                <dt className="inline font-semibold">Category: </dt>
                <dd className="inline">{candidate.category ?? "not recorded"}</dd>
              </div>
              <div>
                <dt className="inline font-semibold">Current Status: </dt>
                <dd className="inline">{STATUS_LABEL[candidate.status] ?? candidate.status}</dd>
              </div>
              <div>
                <dt className="inline font-semibold">Description Similarity: </dt>
                <dd className="inline font-extrabold">{candidate.descriptionMatch}%</dd>
                <dd className="ml-1 inline text-[0.72rem]">
                  ({candidate.method === "semantic" ? "by meaning" : "by words; the language model was not used"})
                </dd>
              </div>
              <div>
                <dt className="inline font-semibold">Overall match: </dt>
                <dd className="inline font-extrabold">{candidate.match}%</dd>
                {candidate.reasons.length > 0 && <dd className="ml-1 inline text-[0.72rem]">({candidate.reasons.join(", ")})</dd>}
              </div>
            </dl>
            {candidate.subject && <p className="m-0 text-[0.78rem] italic">&ldquo;{candidate.subject}&rdquo;</p>}
            <div className="flex flex-wrap items-center gap-2">
              <Link
                href={`/l1/complaints/${candidate.id}`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex h-9 items-center rounded-full border border-amber-400 bg-white px-4 text-[0.78rem] font-bold text-amber-950 no-underline"
              >
                View Existing Complaint
              </Link>
              <PillButton primary={picked === "related"} onClick={() => onChoose(candidate.id, "related")}>
                {picked === "related" ? "Linked as related" : "Link as Related Complaint"}
              </PillButton>
              <PillButton primary={picked === "not_duplicate"} onClick={() => onChoose(candidate.id, "not_duplicate")}>
                {picked === "not_duplicate" ? "Continuing as new" : "Continue as New Complaint"}
              </PillButton>
              <button
                type="button"
                onClick={() => onChoose(candidate.id, "duplicate_of")}
                className={`h-9 cursor-pointer rounded-full border px-4 text-[0.78rem] font-bold ${
                  picked === "duplicate_of" ? "border-amber-900 bg-amber-900 text-white" : "border-amber-400 bg-transparent text-amber-950"
                }`}
              >
                {picked === "duplicate_of" ? "Marked as duplicate" : "It is a duplicate"}
              </button>
            </div>
          </section>
        );
      })}
      <p className="m-0 text-[0.75rem] text-amber-900">
        Nothing is merged or deleted, and a complaint is never rejected because of a similarity. A report from another passenger
        can be useful evidence. Your choice is recorded in the history. A duplicate is rejected by you, with a reason that names
        the earlier case.
      </p>
    </div>
  );
}

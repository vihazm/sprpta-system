"use client";

import { useState } from "react";
import { Note } from "@/components/dashboard/Note";
import { Icon } from "@/components/dashboard/icons";
import { Card, CardHeading, Chip, PillButton } from "@/components/dashboard/ui";
import { api } from "@/lib/api-client";

type Role = "l2" | "l3";
type Clause = {
  version_id: number; position: number; ref: string; document_key: string; version_label: string;
  page_start: number; page_end: number; text: string; amounts: { amount: string; note: string }[];
};
type Citation = Clause & { reason: string | null };
// The API client hides 5xx details; these two are expected AI outcomes, so say what to do next.
const AI_ERRORS: Record<number, string> = {
  503: "AI suggestions are unavailable. Continue the review manually.",
  504: "The suggestion took too long. Continue the review manually.",
};
type SuggestionResult = {
  status: string; suggestion_id: number; suggestion: string | null; citations: Citation[]; considered: Clause[];
};
/** Where the officer's answer about one clause of their suggestion is saved. */
type Feedback = { complaintId: number | string; suggestionId: number };

export function CaseAiSuggestion({
  complaintId, role = "l2",
}: { complaintId?: number; role?: Role }) {
  const [caseId, setCaseId] = useState("");
  const id = complaintId ?? caseId.trim();
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<SuggestionResult | null>(null);
  const [error, setError] = useState("");
  const [followed, setFollowed] = useState<boolean | null>(null);

  async function requestSuggestion() {
    setPending(true);
    setResult(null);
    setError("");
    setFollowed(null);
    try {
      const response = await api<SuggestionResult>(
        `/api/${role}/cases/${id}/suggestion-demo`,
        { method: "POST" },
      );
      if (response.ok) setResult(response.data);
      else setError(AI_ERRORS[response.status ?? 0] ?? response.message);
    } finally {
      setPending(false);
    }
  }

  async function answerFollowed(value: boolean) {
    if (!result) return;
    const response = await api(
      `/api/${role}/cases/${id}/suggestion-demo/${result.suggestion_id}/followed`,
      { method: "PUT", body: { followed: value } },
    );
    if (response.ok) setFollowed(value);
    else setError(response.message);
  }

  const feedback = result ? { complaintId: id, suggestionId: result.suggestion_id } : undefined;
  return (
    <Card className="gap-3">
      <CardHeading title="AI suggestion" subtitle="Advisory only. The officer decides." />
      {complaintId === undefined && (
        <label className="grid gap-1 text-sm">
          Escalated complaint ID
          <input
            className="w-48 rounded-lg border border-slate-300 px-3 py-2"
            inputMode="numeric"
            value={caseId}
            disabled={pending}
            onChange={(event) => {
              setCaseId(event.currentTarget.value);
              setResult(null);
              setError("");
            }}
          />
        </label>
      )}
      <div>
        <PillButton primary disabled={pending || !/^[1-9]\d{0,18}$/.test(String(id))} onClick={() => void requestSuggestion()}>
          {pending ? "Checking evidence…" : "Request suggestion"}
        </PillButton>
      </div>
      {error && <div role="alert"><Note tone="alert">{error}</Note></div>}
      {result && (
        <div role="status" className="space-y-3 text-sm">
          {result.suggestion && result.citations.length > 0 ? (
            <>
              <p className="rounded-2xl bg-[#fdf3f5] p-4 leading-[1.6] text-slate-ink">{result.suggestion}</p>
              <SectionLabel>
                Based on {result.citations.length === 1 ? "this policy clause" : `these ${result.citations.length} policy clauses`}.
                Read each one in the original PDF before you decide.
              </SectionLabel>
              <ol className="grid gap-3">
                {result.citations.map((citation) => (
                  <ClauseCard key={`${citation.version_id}-${citation.position}`} clause={citation} role={role}
                    reason={citation.reason} feedback={feedback} />
                ))}
              </ol>
            </>
          ) : (
            <Note>No relevant policy clause was found. Continue the review manually.</Note>
          )}
          {result.considered.length > 0 && (
            <details className="rounded-2xl border border-dashed border-[#ecd2d8] p-3">
              <summary className="cursor-pointer font-bold text-slate-muted">
                Also checked by the AI, but not relied on ({result.considered.length})
              </summary>
              <p className="mt-2 text-muted">
                If one of these does apply, mark it helpful so the AI can be improved.
              </p>
              <ol className="mt-2 grid gap-3">
                {result.considered.map((clause) => (
                  <ClauseCard key={`${clause.version_id}-${clause.position}`} clause={clause} role={role} feedback={feedback} />
                ))}
              </ol>
            </details>
          )}
          {result.suggestion && result.citations.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <span>Did you follow this suggestion?</span>
              <PillButton disabled={followed !== null} onClick={() => void answerFollowed(true)}>Yes</PillButton>
              <PillButton disabled={followed !== null} onClick={() => void answerFollowed(false)}>No</PillButton>
              {followed !== null && <span>Saved</span>}
            </div>
          )}
        </div>
      )}
      <PolicySearch role={role} />
    </Card>
  );
}

function SectionLabel({ children }: { children: React.ReactNode }) {
  return <p className="text-[0.69rem] font-bold uppercase tracking-[0.09em] text-muted">{children}</p>;
}

const pages = (c: Clause) => (c.page_start === c.page_end ? `page ${c.page_start}` : `pages ${c.page_start}–${c.page_end}`);
const clauseUrl = (role: Role, c: Clause) => `/api/${role}/policies/${c.version_id}/clauses/${c.position}`;

/** One clause: which policy, where in the PDF, its words, its page with the clause highlighted, and the PDF itself. */
function ClauseCard({
  clause, role, reason, feedback,
}: { clause: Clause; role: Role; reason?: string | null; feedback?: Feedback }) {
  const [open, setOpen] = useState(false);
  const [page, setPage] = useState<number | null>(null);
  const long = clause.text.length > 400;
  const label = /^\d/.test(clause.ref) ? `Clause ${clause.ref}` : clause.ref;
  const url = clauseUrl(role, clause);
  return (
    <li className="grid gap-2 rounded-2xl border border-[#ecd2d8] bg-white p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-crimson"><Icon name="file" size={16} /></span>
        <span className="font-extrabold text-slate-ink">{clause.document_key}</span>
        <Chip>{clause.version_label}</Chip>
      </div>
      <p className="text-[0.8rem] font-bold text-slate-muted">{label} · PDF {pages(clause)}</p>
      {reason && (
        <p className="flex gap-2 rounded-xl bg-[#f6f7f9] px-3 py-2 leading-[1.5] text-slate-ink">
          <span className="text-crimson"><Icon name="bulb" size={15} /></span>
          <span><b>Why it applies:</b> {reason}</span>
        </p>
      )}
      {clause.amounts.length > 0 && (
        <div className="rounded-xl border border-[#f0c9d1] bg-[#fff8f9] px-3 py-2">
          <p className="text-[0.69rem] font-bold uppercase tracking-[0.09em] text-crimson">
            Fine or fee in this clause
          </p>
          <ul className="mt-1 grid gap-0.5">
            {clause.amounts.map((fee) => (
              <li key={`${fee.amount}-${fee.note}`} className="flex flex-wrap items-baseline gap-x-2">
                <b className="text-[0.95rem] text-slate-ink">{fee.amount}</b>
                {fee.note && <span className="text-slate-muted">{fee.note}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      <blockquote className={`border-l-[3px] border-crimson/40 pl-3 leading-[1.6] text-slate-ink ${long && !open ? "line-clamp-4" : ""}`}>
        {clause.text}
      </blockquote>
      <div className="flex flex-wrap items-center gap-2">
        <PillButton primary onClick={() => setPage(page === null ? clause.page_start : null)}>
          <Icon name="search" size={14} />
          {page === null ? "Show it on the page" : "Hide the page"}
        </PillButton>
        <a
          href={`${url}/pdf#page=${clause.page_start}`}
          target="_blank"
          rel="noopener"
          className="focus-ring inline-flex h-[2.1rem] items-center gap-[0.45rem] rounded-full border-[1.5px] border-[#E5E7EB] bg-white px-[0.95rem] text-[0.78rem] font-bold text-slate-ink transition-colors hover:border-crimson hover:text-crimson"
        >
          <Icon name="file" size={14} />
          Open PDF at page {clause.page_start}
        </a>
        {long && <PillButton onClick={() => setOpen(!open)}>{open ? "Show less" : "Show the full clause"}</PillButton>}
      </div>
      {page !== null && (
        <figure className="grid gap-2">
          {clause.page_end > clause.page_start && (
            <div className="flex items-center gap-2">
              <PillButton disabled={page <= clause.page_start} onClick={() => setPage(page - 1)}>
                <Icon name="prev" size={13} /> Previous page
              </PillButton>
              <span className="font-bold text-slate-muted">PDF page {page}</span>
              <PillButton disabled={page >= clause.page_end} onClick={() => setPage(page + 1)}>
                Next page <Icon name="next" size={13} />
              </PillButton>
            </div>
          )}
          {/* eslint-disable-next-line @next/next/no-img-element -- a private, generated image; not for the image optimiser */}
          <img
            src={`${url}/preview?page=${page}`}
            alt={`${clause.document_key}, PDF page ${page}, with ${label} highlighted`}
            className="w-full rounded-xl border border-slate-200"
          />
          <figcaption className="text-muted">The clause is highlighted in yellow on the original page.</figcaption>
        </figure>
      )}
      {feedback && <ClauseFeedback clause={clause} role={role} feedback={feedback} />}
    </li>
  );
}

function ClauseFeedback({ clause, role, feedback }: { clause: Clause; role: Role; feedback: Feedback }) {
  const [answer, setAnswer] = useState<boolean | null>(null);
  const [error, setError] = useState("");
  async function save(helpful: boolean) {
    setError("");
    const response = await api(
      `/api/${role}/cases/${feedback.complaintId}/suggestion-demo/${feedback.suggestionId}/clauses/${clause.version_id}/${clause.position}/helpful`,
      { method: "PUT", body: { helpful } },
    );
    if (response.ok) setAnswer(helpful);
    else setError(response.message);
  }
  return (
    <div className="flex flex-wrap items-center gap-2 border-t border-[#f3e4e8] pt-2 text-[0.8rem]">
      <span className="text-slate-muted">Was this clause helpful for this case?</span>
      <PillButton primary={answer === true} onClick={() => void save(true)}>Yes</PillButton>
      <PillButton primary={answer === false} onClick={() => void save(false)}>No</PillButton>
      {answer !== null && <span className="text-muted">Saved</span>}
      {error && <span role="alert" className="text-crimson">{error}</span>}
    </div>
  );
}

/** The officer's own search of the policies in force, for when the AI missed a clause. */
function PolicySearch({ role }: { role: Role }) {
  const [query, setQuery] = useState("");
  const [pending, setPending] = useState(false);
  const [found, setFound] = useState<Clause[] | null>(null);
  const [error, setError] = useState("");
  async function search() {
    setPending(true);
    setError("");
    try {
      const response = await api<{ clauses: Clause[] }>(`/api/${role}/policies/search`, { method: "POST", body: { query } });
      if (response.ok) setFound(response.data.clauses);
      else setError(response.message);
    } finally {
      setPending(false);
    }
  }
  return (
    <div role="search" className="grid gap-2 border-t border-[#f3e4e8] pt-3 text-sm">
      <SectionLabel>Search the policies yourself</SectionLabel>
      <div className="flex flex-wrap gap-2">
        <input
          className="min-w-0 flex-1 rounded-full border border-slate-300 px-4 py-2"
          placeholder="For example: charged more than the approved fare"
          value={query}
          maxLength={1000}
          aria-label="Search the policies"
          onChange={(event) => setQuery(event.currentTarget.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !pending && query.trim().length >= 3) void search();
          }}
        />
        <PillButton primary disabled={pending || query.trim().length < 3} onClick={() => void search()}>
          <Icon name="search" size={14} />
          {pending ? "Searching…" : "Search"}
        </PillButton>
      </div>
      {error && <div role="alert"><Note tone="alert">{error}</Note></div>}
      {found && (found.length === 0 ? (
        <Note>No clause in the policies in force matches. Try other words.</Note>
      ) : (
        <ol className="grid gap-3" aria-label="Matching policy clauses">
          {found.map((clause) => (
            <ClauseCard key={`${clause.version_id}-${clause.position}`} clause={clause} role={role} />
          ))}
        </ol>
      ))}
    </div>
  );
}

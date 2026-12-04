"use client";

import { useState } from "react";
import { Note } from "@/components/dashboard/Note";
import { Icon } from "@/components/dashboard/icons";
import { Card, CardHeading, Chip, PillButton } from "@/components/dashboard/ui";
import { api } from "@/lib/api-client";

type Citation = {
  version_id: number; ref: string; document_key: string; version_label: string;
  page_start: number; page_end: number; text: string;
};
// The API client hides 5xx details; these two are expected AI outcomes, so say what to do next.
const AI_ERRORS: Record<number, string> = {
  503: "AI suggestions are unavailable. Continue the review manually.",
  504: "The suggestion took too long. Continue the review manually.",
};
type SuggestionResult = {
  status: string; suggestion_id: number; suggestion: string | null; citations: Citation[];
};

export function CaseAiSuggestion({
  complaintId, role = "l2",
}: { complaintId?: number; role?: "l2" | "l3" }) {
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
        <div role="status" className="space-y-2 text-sm">
          {result.suggestion && result.citations.length > 0 ? (
            <>
              <p className="rounded-2xl bg-[#fdf3f5] p-4 leading-[1.6] text-slate-ink">{result.suggestion}</p>
              <p className="text-[0.69rem] font-bold uppercase tracking-[0.09em] text-muted">
                Based on {result.citations.length === 1 ? "this policy clause" : `these ${result.citations.length} policy clauses`}.
                Read each one in the original PDF before you decide.
              </p>
              <ol className="grid gap-3">
                {result.citations.map((citation) => (
                  <CitationCard
                    key={`${citation.version_id}-${citation.ref}`}
                    citation={citation}
                    pdfUrl={`/api/${role}/cases/${id}/suggestion-demo/${result.suggestion_id}/policies/${citation.version_id}`}
                  />
                ))}
              </ol>
              <div className="flex flex-wrap items-center gap-2">
                <span>Did you follow this suggestion?</span>
                <PillButton disabled={followed !== null} onClick={() => void answerFollowed(true)}>Yes</PillButton>
                <PillButton disabled={followed !== null} onClick={() => void answerFollowed(false)}>No</PillButton>
                {followed !== null && <span>Saved</span>}
              </div>
            </>
          ) : (
            <Note>No relevant policy clause was found. Continue the review manually.</Note>
          )}
        </div>
      )}
    </Card>
  );
}

const pages = (c: Citation) => (c.page_start === c.page_end ? `page ${c.page_start}` : `pages ${c.page_start}–${c.page_end}`);

/** One cited clause: which policy, where in the PDF, its words, and a link that opens the PDF at that page. */
function CitationCard({ citation, pdfUrl }: { citation: Citation; pdfUrl: string }) {
  const [open, setOpen] = useState(false);
  const long = citation.text.length > 400;
  const label = /^\d/.test(citation.ref) ? `Clause ${citation.ref}` : citation.ref;
  return (
    <li className="grid gap-2 rounded-2xl border border-[#ecd2d8] p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-crimson"><Icon name="file" size={16} /></span>
        <span className="font-extrabold text-slate-ink">{citation.document_key}</span>
        <Chip>{citation.version_label}</Chip>
      </div>
      <p className="text-[0.8rem] font-bold text-slate-muted">
        {label} · PDF {pages(citation)}
      </p>
      <blockquote className={`border-l-[3px] border-crimson/40 pl-3 leading-[1.6] text-slate-ink ${long && !open ? "line-clamp-4" : ""}`}>
        {citation.text}
      </blockquote>
      <div className="flex flex-wrap items-center gap-2">
        <a
          href={`${pdfUrl}#page=${citation.page_start}`}
          target="_blank"
          rel="noopener"
          className="focus-ring inline-flex h-[2.1rem] items-center gap-[0.45rem] rounded-full border-[1.5px] border-crimson bg-crimson px-[0.95rem] text-[0.78rem] font-bold text-white transition-colors hover:bg-crimson-hover"
        >
          <Icon name="file" size={14} />
          Open PDF at page {citation.page_start}
        </a>
        {long && (
          <PillButton onClick={() => setOpen(!open)}>{open ? "Show less" : "Show the full clause"}</PillButton>
        )}
      </div>
    </li>
  );
}

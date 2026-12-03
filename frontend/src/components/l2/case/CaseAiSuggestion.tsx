"use client";

import { useState } from "react";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, PillButton } from "@/components/dashboard/ui";
import { api } from "@/lib/api-client";

type Citation = {
  ref: string; document_key: string; version_label: string;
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
              <p>{result.suggestion}</p>
              {result.citations.map((citation) => (
                <div key={`${citation.document_key}-${citation.version_label}-${citation.ref}`}>
                  <p className="font-semibold">
                    {citation.ref} · {citation.document_key} {citation.version_label} · PDF page{" "}
                    {citation.page_start === citation.page_end ? citation.page_start : `${citation.page_start}-${citation.page_end}`}
                  </p>
                  <blockquote>{citation.text}</blockquote>
                </div>
              ))}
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

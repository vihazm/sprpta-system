"use client";

import { useState } from "react";
import { inputClass } from "@/components/dashboard/controls";
import { Note } from "@/components/dashboard/Note";
import { Card, Chip, PillButton, muted } from "@/components/dashboard/ui";
import { findReference, type ReferenceHit } from "@/components/l1/dashboard/api";
import { notify } from "@/lib/notify";
import { decideDuplicate, loadDuplicates } from "./api";
import { DuplicatePanel } from "./DuplicatePanel";
import type { DuplicateCandidate, DuplicateChoice } from "./types";

// Check one registered complaint against earlier complaints on the same bus. It uses the same backend check as the
// complaint form (same vehicle, recent, similar subject); it is not a semantic search. Nothing is merged or deleted.
export function DuplicateCheck() {
  const [reference, setReference] = useState("");
  const [hit, setHit] = useState<ReferenceHit | null>(null);
  const [candidates, setCandidates] = useState<DuplicateCandidate[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function check() {
    if (!reference.trim() || busy) return;
    setBusy(true);
    setHit(null);
    setCandidates(null);
    setMessage(null);
    const found = await findReference(reference.trim());
    if (!found.ok) {
      setMessage(found.status === 404 ? "No complaint with that reference was found." : found.message);
      return setBusy(false);
    }
    setHit(found.data);
    const list = await loadDuplicates(found.data.id);
    if (list.ok) setCandidates(list.data);
    else setMessage(list.message);
    setBusy(false);
  }

  async function choose(candidateId: number, choice: DuplicateChoice) {
    if (!hit) return;
    const result = await decideDuplicate(hit.id, candidateId, choice);
    if (!result.ok) return notify.error("Could not save the choice", result.message);
    setCandidates(result.data);
    notify.success("Choice saved", "Nothing was merged or deleted.");
  }

  return (
    <Card>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void check();
        }}
      >
        <div className="flex flex-col gap-1">
          <label htmlFor="dup-ref" className="text-[0.78rem] font-bold text-ink">Complaint reference</label>
          <input id="dup-ref" value={reference} onChange={(e) => setReference(e.target.value)} maxLength={40} placeholder="Reference number" className={`${inputClass} w-[18rem] max-w-full`} />
        </div>
        <PillButton primary onClick={() => void check()} disabled={busy || !reference.trim()}>Check Existing Matches</PillButton>
      </form>

      {message && <Note tone="alert">{message}</Note>}
      {hit && (
        <div className="flex flex-col gap-3">
          <p className="m-0 text-[0.88rem]">
            <b className="text-ink">{hit.reference}</b> · {hit.subject ?? "No subject"} <Chip>{hit.status}</Chip>
          </p>
          {candidates && candidates.length === 0 && (
            <p className={muted}>No earlier complaint on the same bus in the last 30 days was found. This check only compares complaints about the same vehicle.</p>
          )}
          {candidates && candidates.length > 0 && (
            <>
              <p className="m-0 text-[0.84rem] font-semibold">Similar complaints found. Please review.</p>
              <DuplicatePanel candidates={candidates} onChoose={(id, c) => void choose(id, c)} />
              {!hit.editable && <p className={muted}>This complaint can no longer be changed, so a choice may be refused.</p>}
            </>
          )}
        </div>
      )}
    </Card>
  );
}

"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { CharCount, Field, inputClass, textareaClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { PillButton } from "@/components/dashboard/ui";
import { OUTCOME_LABEL } from "@/components/l2/format";
import { notify } from "@/lib/notify";
import { lodgeAppeal } from "../appeals/api";
import type { RatedComplaint } from "../types";

const MAX_REASON = 2000;

// Record an appeal about a person's rating (UI-L3-10). It can be about one of their decided complaints, which is
// what lets the resolution correct its outcome or move it to the right person.
export function AppealForm({ personId, complaints }: { personId: number; complaints: RatedComplaint[] }) {
  const router = useRouter();
  const [caseId, setCaseId] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    const result = await lodgeAppeal({ personId, caseId: caseId ? Number(caseId) : null, reason: reason.trim() });
    setBusy(false);
    if (!result.ok) return notify.error("Could not record the appeal", result.message);
    notify.success("Appeal recorded", "Resolve it from its page.");
    router.push(`/l3/appeals/${result.data.id}`);
  }

  return (
    <div className="flex flex-col gap-3 border-t border-[#f1ebed] pt-3.5">
      <p className="text-[0.84rem] font-extrabold">Record an appeal</p>
      <Field label="About" htmlFor="appeal-case">
        <select id="appeal-case" className={inputClass} value={caseId} onChange={(e) => setCaseId(e.target.value)}>
          <option value="">The rating in general</option>
          {complaints.map((c) => (
            <option key={c.caseId} value={c.caseId}>
              {c.reference ?? `Case ${c.caseId}`} · {c.severity} · {OUTCOME_LABEL[c.outcome]}
            </option>
          ))}
        </select>
      </Field>
      <Field label="What is disputed" htmlFor="appeal-reason">
        <textarea
          id="appeal-reason"
          className={textareaClass}
          maxLength={MAX_REASON}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder="For example: the complaint was about a different driver on the same bus."
        />
        <CharCount value={reason} max={MAX_REASON} />
      </Field>
      <div className="flex justify-end">
        <PillButton primary className="!h-11 !px-6" disabled={busy || !reason.trim()} onClick={save}>
          <Icon name="check" size={14} />
          Record appeal
        </PillButton>
      </div>
    </div>
  );
}

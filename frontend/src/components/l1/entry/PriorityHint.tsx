"use client";

import { useEffect, useState } from "react";
import { Note } from "@/components/dashboard/Note";
import { PillButton, muted } from "@/components/dashboard/ui";
import { suggestPriority, type PrioritySuggestion } from "./api";
import type { ComplaintFields } from "./types";

// A suggested severity with its reason. The officer takes it or chooses another; it is never set by itself.
export function PriorityHint({ values, onUse }: { values: ComplaintFields; onUse: (severityId: number) => void }) {
  const [suggestion, setSuggestion] = useState<PrioritySuggestion | null>(null);
  const { subject, description, categoryId } = values;
  const empty = !subject.trim() && !description.trim() && categoryId === null;

  useEffect(() => {
    let current = true;
    // Waits until the typing pauses, so there is not a request for every letter.
    const timer = setTimeout(() => {
      if (empty) return setSuggestion(null);
      void suggestPriority(values).then((result) => {
        if (current) setSuggestion(result.ok ? result.data : null);
      });
    }, 500);
    return () => {
      current = false;
      clearTimeout(timer);
    };
    // Only these three fields decide the suggestion.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [subject, description, categoryId]);

  if (!suggestion || empty) return null;
  const taken = values.severityId === suggestion.severity_id;

  return (
    <div className="flex flex-col gap-2" role="status">
      <div className="flex flex-wrap items-center gap-2.5">
        <p className={muted}>
          Suggested: <b>{suggestion.severity}</b>. {suggestion.reason}
        </p>
        {!taken && <PillButton onClick={() => onUse(suggestion.severity_id)}>Use {suggestion.severity}</PillButton>}
      </div>
      {suggestion.urgent && (
        <Note tone="alert">
          Possible immediate risk to safety. Check whether anyone needs help now, and deal with this complaint first.
        </Note>
      )}
    </div>
  );
}

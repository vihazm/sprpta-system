import type { ChipTone } from "@/components/dashboard/ui";
import type { PortalSuggestion, SuggestionKind } from "./types";

// The four steps a complainant sees for a suggestion or a commendation. The register's own statuses stay with staff.
export const SUGGESTION_STEPS = [
  { label: "Submitted", note: "You sent it to SPRPTA." },
  { label: "Received", note: "Checked by SPRPTA and added to the recommendation register." },
  { label: "Under consideration", note: "SPRPTA management is looking at it." },
  { label: "Decided", note: "SPRPTA has made a decision on it." },
];

export const KIND_LABEL: Record<SuggestionKind, string> = {
  improvement: "Improvement suggestion",
  commendation: "Commendation",
};

export function suggestionTone(s: PortalSuggestion): ChipTone {
  if (s.outcome === "not_accepted" || s.outcome === "closed") return "info";
  if (s.outcome === "accepted") return "ok";
  return ({ 1: "brand", 2: "info", 3: "warn", 4: "ok" } as const)[s.step];
}

/** The sentence under a suggestion's progress: what is happening now. */
export function suggestionNext(s: PortalSuggestion): { title: string; detail: string } {
  const praise = s.kind === "commendation";
  if (s.outcome === "not_accepted") {
    return {
      title: "SPRPTA could not take this further",
      detail: "It was checked and not accepted. If you think this is wrong, contact the SPRPTA office.",
    };
  }
  if (s.outcome === "accepted") {
    return praise
      ? { title: "Your commendation was verified", detail: "Thank you. It now counts in the person's service record." }
      : { title: "Your suggestion was accepted", detail: "Thank you. SPRPTA has accepted it to improve the service." };
  }
  if (s.outcome === "closed") {
    return {
      title: "This was considered and closed",
      detail: "SPRPTA looked at it and decided not to take it forward this time. Thank you for sharing it.",
    };
  }
  return {
    1: {
      title: "Waiting for SPRPTA to check it",
      detail: "A Level 1 officer checks everything sent through the portal first. You can still delete it until then.",
    },
    2: {
      title: "SPRPTA has received it",
      detail: praise
        ? "It is in the recommendation register. SPRPTA management will verify it."
        : "It is in the recommendation register, where SPRPTA management reviews suggestions.",
    },
    3: {
      title: "It is under consideration",
      detail: "SPRPTA management is looking at it. This page shows the decision once it is made.",
    },
    4: { title: "A decision was made", detail: "Thank you for sharing it." },
  }[s.step];
}

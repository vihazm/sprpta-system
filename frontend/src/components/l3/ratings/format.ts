import type { ChipTone } from "@/components/dashboard/ui";
import type { RatedPersonType, RatingBand } from "../types";

export const BAND_LABEL: Record<RatingBand, string> = {
  excellent: "Excellent",
  good: "Good",
  needs_improvement: "Needs improvement",
  poor: "Poor",
};

export const BAND_TONE: Record<RatingBand, ChipTone> = { excellent: "ok", good: "info", needs_improvement: "warn", poor: "crit" };

export const PERSON_TYPE_LABEL: Record<RatedPersonType, string> = {
  driver: "Driver",
  conductor: "Conductor",
  sprpta_staff: "SPRPTA staff",
};

/** Why a rating was stored, from the trigger the server records. */
export const TRIGGER_LABEL: Record<string, string> = {
  outcome_change: "A decision was made",
  commendation_verified: "A commendation changed",
  appeal: "An appeal",
  relink: "A complaint was moved",
};

/** A score or weight without a needless ".0": 77 stays 77, 87.5 stays 87.5. */
export const num = (n: number) => String(Math.round(n * 10) / 10);

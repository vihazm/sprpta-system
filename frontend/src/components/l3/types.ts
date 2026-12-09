import type { CaseRow, DecisionOutcome, RecommendationDetail, RecommendationRow, RecommendationStatus } from "@/components/l2/types";

// Shapes used by the Level 3 chairman screens (UC-L3-01, UC-L3-02), in the components' camelCase.

/** waiting: Escalated, not decided yet. decided: Level 3 created the solution document. Overdue is a flag. */
export type EscalatedView = "waiting" | "decided" | "overdue";

/** A case in a Level 3 list. Only the cases escalated to Level 3 open; the other overdue cases are shown for alerts. */
export type EscalatedCase = CaseRow & {
  area: string | null;
  escalatedAt: string | null;
  escalatedBy: string | null;
  reason: string | null;
  openable: boolean;
};

export type EscalatedQuery = {
  view: EscalatedView | null;
  severity: CaseRow["severity"] | null;
  search: string;
  page: number;
};

export type EscalatedPage = {
  items: EscalatedCase[];
  total: number;
  page: number;
  pageSize: number;
  counts: Record<string, number>; // waiting, decided, overdue and all
};

export type Activity = {
  occurredAt: string;
  actor: string | null;
  role: string;
  action: string;
  reference: string | null;
  toStatus: string | null;
};

export type L3DashboardData = {
  counts: Record<string, number>; // registered cases per status, plus "all" and "overdue"
  month: { received: number; closed: number; overdue: number };
  escalated: EscalatedCase[]; // the most urgent cases waiting for Level 3
  overdue: EscalatedCase[]; // the most overdue cases anywhere in the system
  overdueAtLevel2: number;
  recommendations: { counts: Record<string, number>; latest: RecommendationRow[] };
  activity: Activity[];
};

/** One line of a recommendation's History, from the audit trail. A status change also has the two statuses. */
export type RecommendationEvent = {
  occurredAt: string;
  actor: string | null;
  action: string;
  fromStatus: RecommendationStatus | null;
  toStatus: RecommendationStatus | null;
};

export type ManagedRecommendation = RecommendationDetail & { history: RecommendationEvent[] };

// Staff ratings and their appeals (UI-L3-09, UI-L3-10).
export type RatedPersonType = "driver" | "conductor" | "sprpta_staff";
export type RatingBand = "excellent" | "good" | "needs_improvement" | "poor";

export type RatingRow = {
  personId: number;
  name: string;
  personType: RatedPersonType;
  penalty: number;
  credits: number;
  score: number;
  band: RatingBand;
};

export type RatingPage = { items: RatingRow[]; total: number; page: number; pageSize: number };

export type RatedComplaint = {
  caseId: number;
  reference: string | null;
  severity: string;
  outcome: DecisionOutcome;
  weight: number; // what it adds to the penalty, 0 when not substantiated
  decidedOn: string;
};

export type Appeal = {
  id: number;
  personId: number;
  personName: string;
  caseId: number | null;
  reference: string | null;
  severity: string | null;
  outcome: DecisionOutcome | null; // the disputed complaint's outcome as it stands now
  reason: string;
  status: "open" | "resolved";
  recordedBy: string;
  lodgedAt: string;
  resolvedBy: string | null;
  resolvedAt: string | null;
  resolution: string | null;
  scoreBefore: number | null;
  scoreAfter: number | null;
};

export type PersonRating = {
  personId: number;
  name: string;
  personType: RatedPersonType;
  staffNumber: string | null;
  score: number;
  band: RatingBand;
  penalty: number;
  credits: number;
  windowStart: string;
  windowEnd: string;
  formula: { penaltyMultiplier: number; creditValue: number; creditCap: number; windowMonths: number; version: number };
  complaints: RatedComplaint[];
  pending: { caseId: number; reference: string | null; severity: string; status: string }[];
  commendations: { id: number; title: string; verifiedOn: string }[];
  history: { computedAt: string; score: number; band: RatingBand; trigger: string; version: number }[];
  appeals: Appeal[];
};

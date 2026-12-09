import type { CaseRow, RecommendationDetail, RecommendationRow, RecommendationStatus } from "@/components/l2/types";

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

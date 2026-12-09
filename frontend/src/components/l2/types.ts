import type { Severity } from "@/components/dashboard/severity";

// Shapes used by the Level 2 area officer screens (UC-L2-01 to UC-L2-08), in the components' camelCase.

/** The statuses a case can have once it reaches Level 2 (UI Flow 1.2). Overdue is a flag, never a status. */
export type CaseStatus =
  | "forwarded"
  | "under_review"
  | "awaiting_implementation"
  | "done_awaiting_approval"
  | "escalated"
  | "closed";

/** Level 3 decides the cases escalated to it with the same screens, so the case calls take the level too. */
export type Level = "l2" | "l3";

/** A status to filter the cases by, or Overdue. */
export type CaseFilter = CaseStatus | "overdue";
export type CaseSort = "urgent" | "newest";
export type DueKind = "decide" | "close"; // decide-by while it waits for a decision, close-by after that

export type CaseRow = {
  id: number;
  reference: string;
  status: CaseStatus;
  subject: string | null;
  vehicle: string | null;
  severity: Severity;
  forwardedAt: string | null;
  dueKind: DueKind | null;
  dueAt: string | null;
  overdue: boolean;
  dueSoon: boolean; // not overdue yet, and the target is at most the due-soon days away
};

/** The workload board's groups, by the calendar days left to the target. */
export type WorkloadGroupKey = "overdue" | "today" | "soon" | "week" | "later";
export type WorkloadRow = CaseRow & {
  daysLeft: number | null; // negative once overdue
  waitingSince: string | null; // for a case waiting for approval: when the ground staff marked it done
};
export type WorkloadGroup = { key: WorkloadGroupKey; count: number; items: WorkloadRow[] };
export type WorkloadSection = { count: number; groups: WorkloadGroup[] };
export type WorkloadData = {
  overdue: number;
  dueSoon: number;
  dueSoonDays: number;
  withGroundStaff: number;
  waitingForApproval: number;
  decide: WorkloadSection; // needs a decision
  implement: WorkloadSection; // with the ground staff
  approve: WorkloadRow[]; // marked done, oldest first
};

/** The area report of a period beside the same number of days before it (UI-L2 Reports). */
export type ReportCount = { current: number; previous: number };
export type ReportMeasure = { current: number | null; previous: number | null };
export type ReportRow = { key: string; label: string; current: number; previous: number };
export type AreaReport = {
  area: string;
  dateFrom: string; // plain days, "2026-11-01"
  dateTo: string;
  previousFrom: string;
  previousTo: string;
  generatedAt: string;
  received: ReportCount;
  decided: ReportCount;
  closed: ReportCount;
  escalated: ReportCount;
  overdueNow: number;
  averageDecideDays: ReportMeasure;
  onTimePercent: ReportMeasure;
  byCategory: ReportRow[];
  bySeverity: ReportRow[];
  byOutcome: ReportRow[];
  byAction: ReportRow[];
};

/** The repeat-offender watchlist: buses and operators with repeated complaints in the area. */
export type WatchlistKind = "vehicles" | "owners";
export type WatchlistRow = {
  id: number; // the bus's id, or the operator's (person) id
  name: string; // the bus number, or the operator's name
  vehicleType: string | null;
  buses: number | null; // operators only
  complaints: number;
  substantiated: number;
  latest: string | null;
  topCategory: string | null;
  actions: { action: DecisionAction; count: number }[];
};
export type WatchlistData = {
  kind: WatchlistKind;
  minComplaints: number;
  months: number;
  unmatched: number; // complaints that cannot be grouped, left out
  items: WatchlistRow[];
};
export type WatchlistCase = {
  id: number;
  reference: string;
  subject: string | null;
  status: CaseStatus;
  registeredAt: string | null;
  category: string | null;
  vehicle: string | null;
  action: DecisionAction | null;
  outcome: DecisionOutcome | null;
};
export type WatchlistHint = { vehicleId: number; vehicleNumber: string; complaints: number; substantiated: number; months: number };

export type CaseQuery = {
  status: CaseFilter | null;
  severity: Severity | null;
  search: string;
  sort: CaseSort;
  page: number;
};

export type CasePage = {
  items: CaseRow[];
  total: number;
  page: number;
  pageSize: number;
  counts: Record<string, number>; // per status, plus "all" and "overdue"
};

export type TimeTarget = { severity: Severity; forwardDays: number; decideDays: number; closeDays: number };

export type RecommendationType = "improvement" | "commendation";
export type RecommendationStatus =
  | "new"
  | "acknowledged"
  | "under_consideration"
  | "accepted_implemented"
  | "declined"
  | "commendation_verified";

export type RecommendationRow = {
  id: number;
  type: RecommendationType;
  status: RecommendationStatus;
  title: string;
  receivedDate: string | null;
  createdAt: string;
};

export type RecommendationPage = {
  items: RecommendationRow[];
  total: number;
  page: number;
  pageSize: number;
  counts: Record<string, number>; // per status, plus "all"
};

export type RecommendationDetail = RecommendationRow & {
  details: string;
  medium: string | null;
  person: string | null; // the person commended
  enteredBy: string;
  statusChangedAt: string | null;
};

export type DashboardData = {
  counts: Record<string, number>; // the area's cases per status, plus "all" and "overdue"
  arrivedToday: number;
  decidedToday: number;
  closedThisMonth: number;
  urgent: number; // critical cases still waiting for a decision
  nextCaseId: number | null;
  overdue: CaseRow[];
  averageDecideDays: number | null;
  targets: TimeTarget[];
  recommendations: RecommendationRow[];
  statistics: AreaStatistics;
};

/** The officer's area over the last 12 months. */
export type AreaStatistics = {
  cases: number;
  categories: { name: string; count: number }[]; // the five most common
  outcomes: Partial<Record<DecisionOutcome, number>>; // decided cases only
};

export type DecisionAction = "warning" | "fine" | "suspension" | "legal_action" | "no_action";
export type DecisionOutcome = "substantiated" | "partly_substantiated" | "not_substantiated";

export type HistoryEntry = {
  occurredAt: string;
  actor: string | null;
  role: string;
  action: string;
  fromStatus: string | null;
  toStatus: string | null;
  reason: string | null;
};

export type CaseDetail = CaseRow & {
  description: string | null;
  category: string | null;
  target: string | null; // who the complaint is against
  accused: string | null;
  medium: string | null;
  isAnonymous: boolean;
  complainant: string | null;
  complainantType: string | null; // passenger, driver, conductor, owner or other
  hasContact: boolean;
  complaintDate: string | null;
  incidentTime: string | null;
  incidentLocation: string | null;
  busVerification: string | null; // what Level 1's check of the bus against the daily records found
  driverOnDuty: string | null;
  conductorOnDuty: string | null;
  vehicleType: string | null;
  permit: string | null;
  owner: string | null;
  routeStand: string | null;
  area: string | null;
  registeredAt: string | null;
  forwardedBy: string | null;
  attachments: { id: number; name: string; type: string; size: number }[];
  earlier: {
    id: number;
    reference: string;
    subject: string | null;
    status: string;
    registeredAt: string | null;
    area: string | null;
    ownArea: boolean; // a case of another area is a summary only and cannot be opened
    action: DecisionAction | null;
    outcome: DecisionOutcome | null;
  }[];
  watchlist: WatchlistHint | null; // set when the case's bus is on the area's watchlist (Level 2 only)
  duplicates: { reference: string | null; link: "not_duplicate" | "duplicate_of" | "related" }[];
  history: HistoryEntry[];
  decision: {
    action: DecisionAction;
    outcome: DecisionOutcome;
    reasoning: string;
    decidedBy: string;
    decidedAt: string;
  } | null;
  solutionDocument: {
    summary: string;
    verdict: string;
    details: string | null;
    generatedBy: string;
    generatedAt: string;
  } | null;
  // The ground staff's "Mark as done", and the approval that closes the case.
  implementation: {
    doneBy: string;
    doneAt: string;
    note: string;
    approvedBy: string | null;
    approvedAt: string | null;
  } | null;
  escalation: { reason: string; escalatedBy: string; escalatedAt: string } | null;
};

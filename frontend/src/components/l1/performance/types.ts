// The shapes the performance leaderboard screens use (camelCase). The API's snake_case is converted in api.ts only.

export type PerformanceRole = "driver" | "conductor";
export type PerformanceBand = "excellent" | "good" | "satisfactory" | "needs_improvement" | "critical";
export type PerformanceSort = "rank" | "score_asc" | "name" | "complaints" | "violations";

export type PolicyRule = { code: string; label: string; decisionAction: string | null; points: number };

export type PerformancePolicy = {
  version: number;
  name: string;
  isDemonstration: boolean;
  periodStart: string;
  baseScore: number;
  bandLimits: Record<string, number>;
  reviewBelow: number;
  rules: PolicyRule[];
};

export type LeaderboardRow = {
  personId: number;
  rank: number;
  name: string;
  registrationId: string | null;
  role: PerformanceRole;
  area: string | null;
  receivedComplaints: number;
  confirmedViolations: number;
  pointsDeducted: number;
  score: number;
  band: PerformanceBand;
  bandLabel: string;
  limitedHistory: boolean;
};

export type LeaderboardPage = {
  items: LeaderboardRow[];
  total: number;
  page: number;
  pageSize: number;
  policyVersion: number;
  periodStart: string;
};

export type PerformanceOverview = {
  registeredDrivers: number;
  registeredConductors: number;
  confirmedViolations: number;
  personnelRequiringReview: number;
  pendingAttribution: number;
  bands: Record<PerformanceBand, number>;
  policy: PerformancePolicy;
  needsAttention: LeaderboardRow[];
  areas: { id: number; name: string }[];
};

export type PersonPerformance = {
  personId: number;
  name: string;
  registrationId: string | null;
  role: PerformanceRole;
  area: string | null;
  score: number;
  band: PerformanceBand;
  bandLabel: string;
  rank: number;
  rankedOf: number;
  lastUpdated: string | null;
  activePoints: number;
  limitedHistory: boolean;
  counts: { received: number; pending: number; confirmed: number; dismissed: number };
  effectiveActions: { label: string; count: number; points: number }[];
  pendingAttribution: number;
  chart: { at: string; score: number }[];
  chartAvailable: boolean;
  policy: PerformancePolicy;
};

export type HistoryStatus = "applied" | "reversed" | "reversal" | "pending_attribution" | "attributed";

export type HistoryEvent = {
  id: number;
  eventType: string;
  label: string;
  points: number;
  effectiveAt: string;
  recordedAt: string;
  complaintId: number;
  complaintReference: string | null;
  reversalOfEventId: number | null;
  status: HistoryStatus;
  reason: string | null;
  policyVersion: number;
};

export type HistoryPage = { items: HistoryEvent[]; total: number; page: number; pageSize: number };

export type PersonComplaint = {
  complaintId: number;
  referenceNumber: string | null;
  complaintDate: string | null;
  status: string;
  severity: string | null;
  stage: "pending" | "confirmed" | "dismissed";
  points: number;
  impact: string;
};

export type PersonComplaintPage = { items: PersonComplaint[]; total: number; page: number; pageSize: number };

export type ImpactState =
  | "investigation_pending"
  | "pending_approval"
  | "dismissed"
  | "pending_attribution"
  | "applied"
  | "reversed";

export type ComplaintImpact = { state: ImpactState; label: string; role: PerformanceRole; personId: number | null; personName: string | null; points: number; note: string };

export type LeaderboardQuery = {
  role: PerformanceRole;
  search: string;
  area: string;
  band: PerformanceBand | "";
  sort: PerformanceSort;
  page: number;
  pageSize: number;
  startDate: string;
  endDate: string;
};

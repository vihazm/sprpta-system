import { api, type ApiResult } from "@/lib/api-client";
import type { Severity } from "@/components/dashboard/severity";
import type {
  AreaReport,
  AreaStatistics,
  CaseDetail,
  CasePage,
  CaseQuery,
  CaseRow,
  CaseStatus,
  DashboardData,
  DecisionAction,
  DecisionOutcome,
  Level,
  WorkloadData,
  WorkloadGroup,
  WorkloadRow,
  WorkloadSection,
  RecommendationDetail,
  RecommendationPage,
  RecommendationRow,
  RecommendationStatus,
  RecommendationType,
  WatchlistCase,
  WatchlistData,
  WatchlistKind,
} from "./types";

// The calls behind the Level 2 screens. The API speaks snake_case and the components camelCase, so the
// conversion happens here and nowhere else.

const CASES = "/api/l2/cases";
const casesOf = (level: Level) => `/api/${level}/cases`; // the calls Level 2 and Level 3 share

export type CaseRowIn = {
  id: number;
  reference_number: string;
  status: CaseStatus;
  subject: string | null;
  vehicle_number: string | null;
  severity: string;
  forwarded_at: string | null;
  due_kind: CaseRow["dueKind"];
  due_at: string | null;
  overdue: boolean;
  due_soon: boolean;
};

export type RecommendationIn = {
  id: number;
  recommendation_type: RecommendationType;
  status: RecommendationStatus;
  title: string;
  received_date: string | null;
  created_at: string;
};

export function mapData<A, B>(result: ApiResult<A>, convert: (data: A) => B): ApiResult<B> {
  return result.ok ? { ok: true, data: convert(result.data) } : result;
}

export function toRow(r: CaseRowIn): CaseRow {
  return {
    id: r.id,
    reference: r.reference_number,
    status: r.status,
    subject: r.subject,
    vehicle: r.vehicle_number,
    severity: r.severity as Severity,
    forwardedAt: r.forwarded_at,
    dueKind: r.due_kind,
    dueAt: r.due_at,
    overdue: r.overdue,
    dueSoon: r.due_soon,
  };
}

export function toRecommendation(r: RecommendationIn): RecommendationRow {
  return {
    id: r.id,
    type: r.recommendation_type,
    status: r.status,
    title: r.title,
    receivedDate: r.received_date,
    createdAt: r.created_at,
  };
}

export type RecommendationDetailIn = RecommendationIn & {
  details: string;
  medium: string | null;
  person: string | null;
  entered_by: string;
  status_changed_at: string | null;
};

export const toRecommendationDetail = (r: RecommendationDetailIn): RecommendationDetail => ({
  ...toRecommendation(r),
  details: r.details,
  medium: r.medium,
  person: r.person,
  enteredBy: r.entered_by,
  statusChangedAt: r.status_changed_at,
});

// ---------------------------------------------------------------- dashboard and list

export async function loadDashboard(): Promise<ApiResult<DashboardData>> {
  const result = await api<{
    counts: Record<string, number>;
    arrived_today: number;
    decided_today: number;
    closed_this_month: number;
    urgent: number;
    next_case_id: number | null;
    overdue: CaseRowIn[];
    average_decide_days: number | null;
    targets: { severity: string; forward_days: number; decide_days: number; close_days: number }[];
    recommendations: RecommendationIn[];
    statistics: AreaStatistics;
  }>("/api/l2/dashboard");
  return mapData(result, (b) => ({
    counts: b.counts,
    arrivedToday: b.arrived_today,
    decidedToday: b.decided_today,
    closedThisMonth: b.closed_this_month,
    urgent: b.urgent,
    nextCaseId: b.next_case_id,
    overdue: b.overdue.map(toRow),
    averageDecideDays: b.average_decide_days,
    targets: b.targets.map((t) => ({
      severity: t.severity as Severity,
      forwardDays: t.forward_days,
      decideDays: t.decide_days,
      closeDays: t.close_days,
    })),
    recommendations: b.recommendations.map(toRecommendation),
    statistics: b.statistics, // its fields are single words, so the shape is the same on both sides
  }));
}

export async function listCases(query: CaseQuery): Promise<ApiResult<CasePage>> {
  const params = new URLSearchParams({ sort: query.sort, page: String(query.page) });
  if (query.status) params.set("status", query.status);
  if (query.severity) params.set("severity", query.severity);
  if (query.search) params.set("search", query.search);
  const result = await api<{ items: CaseRowIn[]; total: number; page: number; page_size: number; counts: Record<string, number> }>(
    `${CASES}?${params}`,
  );
  return mapData(result, (b) => ({ items: b.items.map(toRow), total: b.total, page: b.page, pageSize: b.page_size, counts: b.counts }));
}

// ---------------------------------------------------------------- workload board

type WorkloadRowIn = CaseRowIn & { days_left: number | null; waiting_since: string | null };
type WorkloadSectionIn = { count: number; groups: { key: WorkloadGroup["key"]; count: number; items: WorkloadRowIn[] }[] };

const toWorkloadRow = (r: WorkloadRowIn): WorkloadRow => ({ ...toRow(r), daysLeft: r.days_left, waitingSince: r.waiting_since });
const toSection = (s: WorkloadSectionIn): WorkloadSection => ({
  count: s.count,
  groups: s.groups.map((g) => ({ key: g.key, count: g.count, items: g.items.map(toWorkloadRow) })),
});

export async function loadWorkload(severity: Severity | null): Promise<ApiResult<WorkloadData>> {
  const result = await api<{
    overdue: number;
    due_soon: number;
    due_soon_days: number;
    with_ground_staff: number;
    waiting_for_approval: number;
    decide: WorkloadSectionIn;
    implement: WorkloadSectionIn;
    approve: WorkloadRowIn[];
  }>(`/api/l2/workload${severity ? `?severity=${severity}` : ""}`);
  return mapData(result, (b) => ({
    overdue: b.overdue,
    dueSoon: b.due_soon,
    dueSoonDays: b.due_soon_days,
    withGroundStaff: b.with_ground_staff,
    waitingForApproval: b.waiting_for_approval,
    decide: toSection(b.decide),
    implement: toSection(b.implement),
    approve: b.approve.map(toWorkloadRow),
  }));
}

// ---------------------------------------------------------------- watchlist

export async function loadWatchlist(kind: WatchlistKind): Promise<ApiResult<WatchlistData>> {
  const result = await api<{
    kind: WatchlistKind;
    min_complaints: number;
    months: number;
    unmatched: number;
    items: {
      id: number;
      name: string;
      vehicle_type: string | null;
      buses: number | null;
      complaints: number;
      substantiated: number;
      latest: string | null;
      top_category: string | null;
      actions: WatchlistData["items"][number]["actions"];
    }[];
  }>(`/api/l2/watchlist?kind=${kind}`);
  return mapData(result, (b) => ({
    kind: b.kind,
    minComplaints: b.min_complaints,
    months: b.months,
    unmatched: b.unmatched,
    items: b.items.map((r) => ({
      id: r.id,
      name: r.name,
      vehicleType: r.vehicle_type,
      buses: r.buses,
      complaints: r.complaints,
      substantiated: r.substantiated,
      latest: r.latest,
      topCategory: r.top_category,
      actions: r.actions,
    })),
  }));
}

/** The complaints behind one bus, or behind one operator. */
export async function loadWatchlistCases(kind: WatchlistKind, id: number): Promise<ApiResult<WatchlistCase[]>> {
  const result = await api<{
    name: string;
    items: {
      id: number;
      reference_number: string;
      subject: string | null;
      status: CaseStatus;
      registered_at: string | null;
      category: string | null;
      vehicle_number: string | null;
      action: DecisionAction | null;
      outcome: DecisionOutcome | null;
    }[];
  }>(`/api/l2/watchlist/${kind === "owners" ? "owners/" : ""}${id}`);
  return mapData(result, (b) =>
    b.items.map((c) => ({
      id: c.id,
      reference: c.reference_number,
      subject: c.subject,
      status: c.status,
      registeredAt: c.registered_at,
      category: c.category,
      vehicle: c.vehicle_number,
      action: c.action,
      outcome: c.outcome,
    })),
  );
}

// ---------------------------------------------------------------- area report

export async function loadAreaReport(dateFrom: string, dateTo: string): Promise<ApiResult<AreaReport>> {
  const params = new URLSearchParams({ date_from: dateFrom, date_to: dateTo });
  const result = await api<{
    area: string;
    date_from: string;
    date_to: string;
    previous_from: string;
    previous_to: string;
    generated_at: string;
    received: AreaReport["received"];
    decided: AreaReport["decided"];
    closed: AreaReport["closed"];
    escalated: AreaReport["escalated"];
    overdue_now: number;
    average_decide_days: AreaReport["averageDecideDays"];
    on_time_percent: AreaReport["onTimePercent"];
    by_category: AreaReport["byCategory"];
    by_severity: AreaReport["bySeverity"];
    by_outcome: AreaReport["byOutcome"];
    by_action: AreaReport["byAction"];
  }>(`/api/l2/reports?${params}`);
  return mapData(result, (b) => ({
    area: b.area,
    dateFrom: b.date_from,
    dateTo: b.date_to,
    previousFrom: b.previous_from,
    previousTo: b.previous_to,
    generatedAt: b.generated_at,
    received: b.received, // the counts and rows have single-word fields, so their shape is the same on both sides
    decided: b.decided,
    closed: b.closed,
    escalated: b.escalated,
    overdueNow: b.overdue_now,
    averageDecideDays: b.average_decide_days,
    onTimePercent: b.on_time_percent,
    byCategory: b.by_category,
    bySeverity: b.by_severity,
    byOutcome: b.by_outcome,
    byAction: b.by_action,
  }));
}

/** The PDF and CSV of a period are plain links: the browser downloads them with the session cookie. */
export const reportDownload = (format: "pdf" | "csv", dateFrom: string, dateTo: string) =>
  `/api/l2/reports/${format}?${new URLSearchParams({ date_from: dateFrom, date_to: dateTo })}`;

// ---------------------------------------------------------------- one case

type CaseDetailIn = CaseRowIn & {
  description: string | null;
  category: string | null;
  target: string | null;
  accused: string | null;
  medium: string | null;
  is_anonymous: boolean;
  complainant: string | null;
  has_contact: boolean;
  complainant_type: string | null;
  complaint_date: string | null;
  incident_time: string | null;
  incident_location: string | null;
  bus_verification: string | null;
  driver_on_duty: string | null;
  conductor_on_duty: string | null;
  vehicle_type: string | null;
  permit_number: string | null;
  owner: string | null;
  route_stand: string | null;
  area: string | null;
  registered_at: string | null;
  forwarded_by: string | null;
  attachments: { id: number; file_name: string; mime_type: string; size_bytes: number }[];
  earlier: {
    id: number;
    reference_number: string;
    subject: string | null;
    status: string;
    registered_at: string | null;
    area: string | null;
    own_area: boolean;
    action: DecisionAction | null;
    outcome: DecisionOutcome | null;
  }[];
  watchlist: { vehicle_id: number; vehicle_number: string; complaints: number; substantiated: number; months: number } | null;
  duplicates: { reference_number: string | null; link_type: CaseDetail["duplicates"][number]["link"] }[];
  history: {
    occurred_at: string;
    actor_name: string | null;
    actor_role: string;
    action: string;
    from_status: string | null;
    to_status: string | null;
    reason: string | null;
  }[];
  decision: {
    action: DecisionAction;
    outcome: DecisionOutcome;
    reasoning: string;
    decided_by: string;
    decided_at: string;
  } | null;
  solution_document: {
    summary_text: string;
    verdict_text: string;
    solution_details: string | null;
    generated_by: string;
    generated_at: string;
  } | null;
  implementation: {
    done_by: string;
    done_at: string;
    note: string;
    approved_by: string | null;
    approved_at: string | null;
  } | null;
  escalation: { reason: string; escalated_by: string; escalated_at: string } | null;
};

function toDetail(c: CaseDetailIn): CaseDetail {
  return {
    ...toRow(c),
    description: c.description,
    category: c.category,
    target: c.target,
    accused: c.accused,
    medium: c.medium,
    isAnonymous: c.is_anonymous,
    complainant: c.complainant,
    hasContact: c.has_contact,
    complainantType: c.complainant_type,
    complaintDate: c.complaint_date,
    incidentTime: c.incident_time,
    incidentLocation: c.incident_location,
    busVerification: c.bus_verification,
    driverOnDuty: c.driver_on_duty,
    conductorOnDuty: c.conductor_on_duty,
    vehicleType: c.vehicle_type,
    permit: c.permit_number,
    owner: c.owner,
    routeStand: c.route_stand,
    area: c.area,
    registeredAt: c.registered_at,
    forwardedBy: c.forwarded_by,
    attachments: c.attachments.map((a) => ({ id: a.id, name: a.file_name, type: a.mime_type, size: a.size_bytes })),
    earlier: c.earlier.map((e) => ({
      id: e.id,
      reference: e.reference_number,
      subject: e.subject,
      status: e.status,
      registeredAt: e.registered_at,
      area: e.area,
      ownArea: e.own_area,
      action: e.action,
      outcome: e.outcome,
    })),
    watchlist: c.watchlist
      ? {
          vehicleId: c.watchlist.vehicle_id,
          vehicleNumber: c.watchlist.vehicle_number,
          complaints: c.watchlist.complaints,
          substantiated: c.watchlist.substantiated,
          months: c.watchlist.months,
        }
      : null,
    duplicates: c.duplicates.map((d) => ({ reference: d.reference_number, link: d.link_type })),
    history: c.history.map((h) => ({
      occurredAt: h.occurred_at,
      actor: h.actor_name,
      role: h.actor_role,
      action: h.action,
      fromStatus: h.from_status,
      toStatus: h.to_status,
      reason: h.reason,
    })),
    decision: c.decision && {
      action: c.decision.action,
      outcome: c.decision.outcome,
      reasoning: c.decision.reasoning,
      decidedBy: c.decision.decided_by,
      decidedAt: c.decision.decided_at,
    },
    solutionDocument: c.solution_document && {
      summary: c.solution_document.summary_text,
      verdict: c.solution_document.verdict_text,
      details: c.solution_document.solution_details,
      generatedBy: c.solution_document.generated_by,
      generatedAt: c.solution_document.generated_at,
    },
    implementation: c.implementation && {
      doneBy: c.implementation.done_by,
      doneAt: c.implementation.done_at,
      note: c.implementation.note,
      approvedBy: c.implementation.approved_by,
      approvedAt: c.implementation.approved_at,
    },
    escalation: c.escalation && {
      reason: c.escalation.reason,
      escalatedBy: c.escalation.escalated_by,
      escalatedAt: c.escalation.escalated_at,
    },
  };
}

export async function loadCase(id: number, level: Level = "l2"): Promise<ApiResult<CaseDetail>> {
  return mapData(await api<CaseDetailIn>(`${casesOf(level)}/${id}`), toDetail);
}

/** Opening a Forwarded case moves it to Under review; any other case comes back unchanged. */
export async function startReview(id: number): Promise<ApiResult<CaseDetail>> {
  return mapData(await api<CaseDetailIn>(`${CASES}/${id}/review`, { method: "POST" }), toDetail);
}

export async function recordDecision(
  id: number,
  decision: { action: DecisionAction; outcome: DecisionOutcome; reasoning: string },
  level: Level = "l2",
): Promise<ApiResult<CaseDetail>> {
  return mapData(await api<CaseDetailIn>(`${casesOf(level)}/${id}/decision`, { method: "PUT", body: decision }), toDetail);
}

export async function createSolutionDocument(
  id: number,
  document: { summary: string; solutionDetails: string },
  level: Level = "l2",
): Promise<ApiResult<CaseDetail>> {
  const body = { summary: document.summary, solution_details: document.solutionDetails };
  return mapData(await api<CaseDetailIn>(`${casesOf(level)}/${id}/solution-document`, { method: "POST", body }), toDetail);
}

/** Approve the work the ground staff marked as done. This is what closes the case. */
export async function approveCase(id: number, level: Level = "l2"): Promise<ApiResult<CaseDetail>> {
  return mapData(await api<CaseDetailIn>(`${casesOf(level)}/${id}/approve`, { method: "POST" }), toDetail);
}

export async function escalateCase(id: number, reason: string): Promise<ApiResult<CaseDetail>> {
  return mapData(await api<CaseDetailIn>(`${CASES}/${id}/escalate`, { method: "POST", body: { reason } }), toDetail);
}

/** Where the browser opens a file of the case: an attachment, or the solution document PDF. */
export const attachmentUrl = (caseId: number, attachmentId: number, level: Level = "l2") =>
  `${casesOf(level)}/${caseId}/attachments/${attachmentId}`;
export const solutionDocumentUrl = (caseId: number, level: Level = "l2") => `${casesOf(level)}/${caseId}/solution-document`;

// ---------------------------------------------------------------- recommendations

const recommendationsOf = (level: Level) => `/api/${level}/recommendations`; // the register Level 2 and Level 3 share

export async function listRecommendations(
  query: {
    type: RecommendationType | null;
    status: RecommendationStatus | null;
    search: string;
    page: number;
  },
  level: Level = "l2",
): Promise<ApiResult<RecommendationPage>> {
  const params = new URLSearchParams({ page: String(query.page) });
  if (query.type) params.set("type", query.type);
  if (query.status) params.set("status", query.status);
  if (query.search) params.set("search", query.search);
  const result = await api<{
    items: RecommendationIn[];
    total: number;
    page: number;
    page_size: number;
    counts: Record<string, number>;
  }>(`${recommendationsOf(level)}?${params}`);
  return mapData(result, (b) => ({
    items: b.items.map(toRecommendation),
    total: b.total,
    page: b.page,
    pageSize: b.page_size,
    counts: b.counts,
  }));
}

export async function loadRecommendation(id: number): Promise<ApiResult<RecommendationDetail>> {
  return mapData(await api<RecommendationDetailIn>(`${recommendationsOf("l2")}/${id}`), toRecommendationDetail);
}

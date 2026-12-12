import { type ApiResult, api } from "@/lib/api-client";
import type {
  ComplaintImpact,
  HistoryPage,
  LeaderboardPage,
  LeaderboardQuery,
  LeaderboardRow,
  PerformanceOverview,
  PerformancePolicy,
  PersonComplaintPage,
  PersonPerformance,
  PerformanceRole,
} from "./types";

// The calls behind the Performance Leaderboard. Everything is a read: the score only ever follows from approved
// Level 2 / Level 3 outcomes, so there is nothing here that writes one.

const BASE = "/api/l1/performance";

function map<A, B>(result: ApiResult<A>, convert: (data: A) => B): ApiResult<B> {
  return result.ok ? { ok: true, data: convert(result.data) } : result;
}

type RowIn = {
  person_id: number; rank: number; name: string; registration_id: string | null; role: LeaderboardRow["role"];
  area: string | null; received_complaints: number; confirmed_violations: number; points_deducted: number; score: number;
  band: LeaderboardRow["band"]; band_label: string; limited_history: boolean;
};
type PolicyIn = {
  version: number; name: string; is_demonstration: boolean; period_start: string; base_score: number;
  band_limits: Record<string, number>; review_below: number;
  rules: { code: string; label: string; decision_action: string | null; points: number }[];
};

const row = (r: RowIn): LeaderboardRow => ({
  personId: r.person_id, rank: r.rank, name: r.name, registrationId: r.registration_id, role: r.role, area: r.area,
  receivedComplaints: r.received_complaints, confirmedViolations: r.confirmed_violations, pointsDeducted: r.points_deducted, score: r.score,
  band: r.band, bandLabel: r.band_label, limitedHistory: r.limited_history,
});
const policy = (p: PolicyIn): PerformancePolicy => ({
  version: p.version, name: p.name, isDemonstration: p.is_demonstration, periodStart: p.period_start, baseScore: p.base_score,
  bandLimits: p.band_limits, reviewBelow: p.review_below,
  rules: p.rules.map((r) => ({ code: r.code, label: r.label, decisionAction: r.decision_action, points: r.points })),
});

function dates(query: { startDate?: string; endDate?: string }, params: URLSearchParams) {
  if (query.startDate) params.set("start_date", query.startDate);
  if (query.endDate) params.set("end_date", query.endDate);
}

export const DEFAULT_QUERY: LeaderboardQuery = {
  role: "driver", search: "", area: "", band: "", sort: "rank", page: 1, pageSize: 20, startDate: "", endDate: "",
};

export async function loadOverview(range: { startDate?: string; endDate?: string } = {}): Promise<ApiResult<PerformanceOverview>> {
  const params = new URLSearchParams();
  dates(range, params);
  const result = await api<{
    registered_drivers: number; registered_conductors: number; confirmed_violations: number;
    personnel_requiring_review: number; pending_attribution: number; bands: PerformanceOverview["bands"];
    policy: PolicyIn; needs_attention: RowIn[]; areas: { id: number; name: string }[];
  }>(`${BASE}/overview?${params}`);
  return map(result, (o) => ({
    registeredDrivers: o.registered_drivers, registeredConductors: o.registered_conductors,
    confirmedViolations: o.confirmed_violations, personnelRequiringReview: o.personnel_requiring_review,
    pendingAttribution: o.pending_attribution, bands: o.bands, policy: policy(o.policy), needsAttention: o.needs_attention.map(row), areas: o.areas,
  }));
}

export async function loadLeaderboard(query: LeaderboardQuery): Promise<ApiResult<LeaderboardPage>> {
  const params = new URLSearchParams({ role: query.role, sort: query.sort, page: String(query.page), page_size: String(query.pageSize) });
  if (query.search) params.set("search", query.search);
  if (query.area) params.set("area", query.area);
  if (query.band) params.set("performance_band", query.band);
  dates(query, params);
  const result = await api<{ items: RowIn[]; total: number; page: number; page_size: number; policy_version: number; period_start: string }>(
    `${BASE}/leaderboard?${params}`,
  );
  return map(result, (b) => ({
    items: b.items.map(row), total: b.total, page: b.page, pageSize: b.page_size, policyVersion: b.policy_version, periodStart: b.period_start,
  }));
}

// The scores of the people one directory page shows. The ranks are worked out on the server over everyone, so a
// short list still carries the true score and level.
export async function loadScores(role: PerformanceRole, ids: number[]): Promise<ApiResult<LeaderboardRow[]>> {
  if (ids.length === 0) return { ok: true, data: [] };
  const params = new URLSearchParams({ role, person_ids: ids.join(","), page: "1", page_size: String(ids.length) });
  const result = await api<{ items: RowIn[] }>(`${BASE}/leaderboard?${params}`);
  return map(result, (b) => b.items.map(row));
}

export async function loadPerson(id: number): Promise<ApiResult<PersonPerformance>> {
  const result = await api<{
    person_id: number; name: string; registration_id: string | null; role: PersonPerformance["role"]; area: string | null;
    score: number; band: PersonPerformance["band"]; band_label: string; rank: number; ranked_of: number;
    last_updated: string | null; active_points: number; limited_history: boolean; counts: PersonPerformance["counts"];
    effective_actions: PersonPerformance["effectiveActions"]; pending_attribution: number;
    chart: { at: string; score: number }[]; chart_available: boolean; policy: PolicyIn;
  }>(`${BASE}/people/${id}`);
  return map(result, (p) => ({
    personId: p.person_id, name: p.name, registrationId: p.registration_id, role: p.role, area: p.area, score: p.score,
    band: p.band, bandLabel: p.band_label, rank: p.rank, rankedOf: p.ranked_of, lastUpdated: p.last_updated,
    activePoints: p.active_points, limitedHistory: p.limited_history, counts: p.counts, effectiveActions: p.effective_actions,
    pendingAttribution: p.pending_attribution, chart: p.chart, chartAvailable: p.chart_available, policy: policy(p.policy),
  }));
}

export async function loadHistory(id: number, page: number): Promise<ApiResult<HistoryPage>> {
  const result = await api<{
    items: {
      id: number; event_type: string; label: string; points: number; effective_at: string; recorded_at: string;
      complaint_id: number; complaint_reference: string | null; reversal_of_event_id: number | null;
      status: HistoryPage["items"][number]["status"]; reason: string | null; policy_version: number;
    }[];
    total: number; page: number; page_size: number;
  }>(`${BASE}/people/${id}/history?page=${page}&page_size=10`);
  return map(result, (b) => ({
    items: b.items.map((e) => ({
      id: e.id, eventType: e.event_type, label: e.label, points: e.points, effectiveAt: e.effective_at, recordedAt: e.recorded_at,
      complaintId: e.complaint_id, complaintReference: e.complaint_reference, reversalOfEventId: e.reversal_of_event_id,
      status: e.status, reason: e.reason, policyVersion: e.policy_version,
    })),
    total: b.total, page: b.page, pageSize: b.page_size,
  }));
}

export async function loadPersonComplaints(id: number, page: number): Promise<ApiResult<PersonComplaintPage>> {
  const result = await api<{
    items: {
      complaint_id: number; reference_number: string | null; complaint_date: string | null; status: string;
      severity: string | null; stage: PersonComplaintPage["items"][number]["stage"]; points: number; impact: string;
    }[];
    total: number; page: number; page_size: number;
  }>(`${BASE}/people/${id}/complaints?page=${page}&page_size=10`);
  return map(result, (b) => ({
    items: b.items.map((c) => ({
      complaintId: c.complaint_id, referenceNumber: c.reference_number, complaintDate: c.complaint_date, status: c.status,
      severity: c.severity, stage: c.stage, points: c.points, impact: c.impact,
    })),
    total: b.total, page: b.page, pageSize: b.page_size,
  }));
}

export async function loadComplaintImpact(complaintId: number): Promise<ApiResult<ComplaintImpact | null>> {
  const result = await api<{ state: ComplaintImpact["state"]; label: string; role: ComplaintImpact["role"]; person_id: number | null; person_name: string | null; points: number; note: string } | null>(
    `${BASE}/complaints/${complaintId}/impact`,
  );
  return map(result, (i) => (i ? { state: i.state, label: i.label, role: i.role, personId: i.person_id, personName: i.person_name, points: i.points, note: i.note } : null));
}

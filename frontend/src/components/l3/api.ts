import { type ApiResult, api } from "@/lib/api-client";
import { type CaseRowIn, type RecommendationIn, mapData, toRecommendation, toRow } from "@/components/l2/api";
import type { Activity, EscalatedCase, EscalatedPage, EscalatedQuery, L3DashboardData } from "./types";

// The calls behind the Level 3 screens. The API speaks snake_case and the components camelCase, so the conversion
// happens here. One case opens through the Level 2 calls with the level "l3" (components/l2/api.ts).

type EscalatedCaseIn = CaseRowIn & {
  area: string | null;
  escalated_at: string | null;
  escalated_by: string | null;
  reason: string | null;
  openable: boolean;
};

const toEscalated = (r: EscalatedCaseIn): EscalatedCase => ({
  ...toRow(r),
  area: r.area,
  escalatedAt: r.escalated_at,
  escalatedBy: r.escalated_by,
  reason: r.reason,
  openable: r.openable,
});

export async function listEscalated(query: EscalatedQuery): Promise<ApiResult<EscalatedPage>> {
  const params = new URLSearchParams({ page: String(query.page) });
  if (query.view) params.set("view", query.view);
  if (query.severity) params.set("severity", query.severity);
  if (query.search) params.set("search", query.search);
  const result = await api<{
    items: EscalatedCaseIn[];
    total: number;
    page: number;
    page_size: number;
    counts: Record<string, number>;
  }>(`/api/l3/cases?${params}`);
  return mapData(result, (b) => ({
    items: b.items.map(toEscalated),
    total: b.total,
    page: b.page,
    pageSize: b.page_size,
    counts: b.counts,
  }));
}

export async function loadDashboard(): Promise<ApiResult<L3DashboardData>> {
  const result = await api<{
    counts: Record<string, number>;
    month: L3DashboardData["month"];
    escalated: EscalatedCaseIn[];
    overdue: EscalatedCaseIn[];
    overdue_at_level2: number;
    recommendations: { counts: Record<string, number>; latest: RecommendationIn[] };
    activity: {
      occurred_at: string;
      actor_name: string | null;
      actor_role: string;
      action: string;
      reference_number: string | null;
      to_status: string | null;
    }[];
  }>("/api/l3/dashboard");
  return mapData(result, (b) => ({
    counts: b.counts,
    month: b.month,
    escalated: b.escalated.map(toEscalated),
    overdue: b.overdue.map(toEscalated),
    overdueAtLevel2: b.overdue_at_level2,
    recommendations: { counts: b.recommendations.counts, latest: b.recommendations.latest.map(toRecommendation) },
    activity: b.activity.map(
      (a): Activity => ({
        occurredAt: a.occurred_at,
        actor: a.actor_name,
        role: a.actor_role,
        action: a.action,
        reference: a.reference_number,
        toStatus: a.to_status,
      }),
    ),
  }));
}

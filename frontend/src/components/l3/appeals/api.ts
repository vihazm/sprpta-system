import { type ApiResult, api } from "@/lib/api-client";
import { mapData } from "@/components/l2/api";
import type { DecisionOutcome } from "@/components/l2/types";
import type { Appeal } from "../types";

// The calls behind rating appeals (UI-L3-10). The API speaks snake_case and the components camelCase, so the
// conversion happens here.

export type AppealIn = {
  id: number;
  person_id: number;
  person_name: string;
  complaint_id: number | null;
  reference_number: string | null;
  severity: string | null;
  outcome: DecisionOutcome | null;
  reason: string;
  status: "open" | "resolved";
  recorded_by: string;
  lodged_at: string;
  resolved_by: string | null;
  resolved_at: string | null;
  resolution: string | null;
  score_before: number | null;
  score_after: number | null;
};

export const toAppeal = (a: AppealIn): Appeal => ({
  id: a.id,
  personId: a.person_id,
  personName: a.person_name,
  caseId: a.complaint_id,
  reference: a.reference_number,
  severity: a.severity,
  outcome: a.outcome,
  reason: a.reason,
  status: a.status,
  recordedBy: a.recorded_by,
  lodgedAt: a.lodged_at,
  resolvedBy: a.resolved_by,
  resolvedAt: a.resolved_at,
  resolution: a.resolution,
  scoreBefore: a.score_before,
  scoreAfter: a.score_after,
});

export type AppealStatus = "open" | "resolved";
export type AppealPage = { items: Appeal[]; open: number };

export async function loadAppeals(status?: AppealStatus): Promise<ApiResult<AppealPage>> {
  const result = await api<{ items: AppealIn[]; open: number }>(`/api/l3/appeals${status ? `?status=${status}` : ""}`);
  return mapData(result, (b) => ({ items: b.items.map(toAppeal), open: b.open }));
}

export async function loadAppeal(id: number): Promise<ApiResult<Appeal>> {
  return mapData(await api<AppealIn>(`/api/l3/appeals/${id}`), toAppeal);
}

export async function lodgeAppeal(body: { personId: number; caseId: number | null; reason: string }): Promise<ApiResult<Appeal>> {
  const result = await api<AppealIn>("/api/l3/appeals", {
    method: "POST",
    body: { person_id: body.personId, complaint_id: body.caseId, reason: body.reason },
  });
  return mapData(result, toAppeal);
}

export type Resolution = { resolution: string; outcome: DecisionOutcome | null; relinkToPersonId: number | null };

export async function resolveAppeal(id: number, body: Resolution): Promise<ApiResult<Appeal>> {
  const result = await api<AppealIn>(`/api/l3/appeals/${id}/resolve`, {
    method: "PUT",
    body: { resolution: body.resolution, outcome: body.outcome, relink_to_person_id: body.relinkToPersonId },
  });
  return mapData(result, toAppeal);
}

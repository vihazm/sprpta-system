import { type ApiResult, api } from "@/lib/api-client";
import { type RecommendationDetailIn, mapData, toRecommendationDetail } from "@/components/l2/api";
import type { RecommendationStatus } from "@/components/l2/types";
import type { ManagedRecommendation } from "../types";

// The calls behind recommendation management (UI-L3-06). The list is the Level 2 call with the level "l3"
// (components/l2/api.ts). The API speaks snake_case and the components camelCase, so the conversion happens here.

type ManagedIn = RecommendationDetailIn & {
  history: {
    occurred_at: string;
    actor_name: string | null;
    action: string;
    from_status: RecommendationStatus | null;
    to_status: RecommendationStatus | null;
  }[];
};

const toManaged = (r: ManagedIn): ManagedRecommendation => ({
  ...toRecommendationDetail(r),
  history: r.history.map((h) => ({
    occurredAt: h.occurred_at,
    actor: h.actor_name,
    action: h.action,
    fromStatus: h.from_status,
    toStatus: h.to_status,
  })),
});

export async function loadManaged(id: number): Promise<ApiResult<ManagedRecommendation>> {
  return mapData(await api<ManagedIn>(`/api/l3/recommendations/${id}`), toManaged);
}

export async function changeStatus(id: number, status: RecommendationStatus): Promise<ApiResult<ManagedRecommendation>> {
  const result = await api<ManagedIn>(`/api/l3/recommendations/${id}/status`, { method: "PUT", body: { status } });
  return mapData(result, toManaged);
}

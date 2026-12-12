import { type ApiResult, api } from "@/lib/api-client";
import type { Option } from "@/components/admin/statistics/api";

// The call behind the audit trail viewer (UI-L3-08). It only reads: nothing in the system edits or deletes an entry.

export type AuditEntry = {
  id: number;
  occurredAt: string;
  actor: string | null;
  role: string;
  action: string;
  entityType: string;
  entityId: number | null;
  caseId: number | null;
  reference: string | null;
  openable: boolean; // Level 3 opens only the cases escalated to it
  fromStatus: string | null;
  toStatus: string | null;
  reason: string | null;
};

export type AuditPage = { items: AuditEntry[]; total: number; page: number; pageSize: number; users: Option[]; actions: string[] };

export type AuditQuery = { userId: string; caseRef: string; action: string; from: string; to: string; page: number };

type AuditIn = {
  items: {
    id: number;
    occurred_at: string;
    actor_name: string | null;
    actor_role: string;
    action: string;
    entity_type: string;
    entity_id: number | null;
    complaint_id: number | null;
    reference_number: string | null;
    openable: boolean;
    from_status: string | null;
    to_status: string | null;
    reason: string | null;
  }[];
  total: number;
  page: number;
  page_size: number;
  users: Option[];
  actions: string[];
};

export async function loadAudit(query: AuditQuery): Promise<ApiResult<AuditPage>> {
  const params = new URLSearchParams({ page: String(query.page) });
  const set = (name: string, value: string) => value && params.set(name, value);
  set("user_id", query.userId);
  set("case", query.caseRef);
  set("action", query.action);
  set("date_from", query.from);
  set("date_to", query.to);

  const result = await api<AuditIn>(`/api/l3/audit?${params}`);
  if (!result.ok) return result;
  const b = result.data;
  return {
    ok: true,
    data: {
      items: b.items.map((e) => ({
        id: e.id,
        occurredAt: e.occurred_at,
        actor: e.actor_name,
        role: e.actor_role,
        action: e.action,
        entityType: e.entity_type,
        entityId: e.entity_id,
        caseId: e.complaint_id,
        reference: e.reference_number,
        openable: e.openable,
        fromStatus: e.from_status,
        toStatus: e.to_status,
        reason: e.reason,
      })),
      total: b.total,
      page: b.page,
      pageSize: b.page_size,
      users: b.users,
      actions: b.actions,
    },
  };
}

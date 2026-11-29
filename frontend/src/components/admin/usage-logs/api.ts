import { api } from "@/lib/api-client";

// The call behind the Usage logs screen (UI-AD-10). The rows keep the API's snake_case names.

export type UsageEvent = "login" | "logout" | "login_failed";
export type UsageRole = "l1" | "l2" | "l3" | "admin" | "implementing_staff" | "portal";

export type UsageRow = {
  id: number;
  occurred_at: string;
  who: string; // a complainant's name comes masked
  role: string;
  event: UsageEvent;
  note: string | null; // why a sign-in failed
  ip_address: string | null; // the last part is hidden
};

export type UsagePage = {
  items: UsageRow[];
  total: number;
  page: number;
  page_size: number;
  counts: Record<"all" | UsageEvent, number>;
};

export type UsageFilters = {
  search?: string;
  role?: UsageRole | null;
  event?: UsageEvent | null;
  dateFrom?: string; // yyyy-mm-dd, Sri Lankan days
  dateTo?: string;
  page?: number;
};

export function loadUsage(filters: UsageFilters = {}) {
  const params = new URLSearchParams({ page: String(filters.page ?? 1) });
  if (filters.search) params.set("search", filters.search);
  if (filters.role) params.set("role", filters.role);
  if (filters.event) params.set("event", filters.event);
  if (filters.dateFrom) params.set("date_from", filters.dateFrom);
  if (filters.dateTo) params.set("date_to", filters.dateTo);
  return api<UsagePage>(`/api/admin/usage-logs?${params}`);
}

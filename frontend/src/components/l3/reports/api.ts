import { type ApiResult, api } from "@/lib/api-client";
import type { Option } from "@/components/admin/statistics/api";

// The calls behind Reports and export (UI-L3-07). The preview and the CSV export are the same query on the server.

export type ReportType = "cases" | "decisions" | "recommendations";

export type ReportFilters = {
  from: string; // yyyy-mm-dd, or "" for no limit
  to: string;
  areaId: string; // an id, or "" for all
  categoryId: string;
  severityId: string;
  status: string; // a case status, or ""
  recommendationType: string;
  recommendationStatus: string;
};

export type ReportOptions = { areas: Option[]; categories: Option[]; severities: Option[] };
export type Report = { type: ReportType; title: string; columns: string[]; rows: string[][]; total: number };

export const emptyFilters: ReportFilters = {
  from: "",
  to: "",
  areaId: "",
  categoryId: "",
  severityId: "",
  status: "",
  recommendationType: "",
  recommendationStatus: "",
};

/** The filters each report uses. The others are left out of the request. */
export const FILTERS_OF: Record<ReportType, (keyof ReportFilters)[]> = {
  cases: ["from", "to", "areaId", "categoryId", "severityId", "status"],
  decisions: ["from", "to", "areaId", "categoryId", "severityId"],
  recommendations: ["from", "to", "recommendationType", "recommendationStatus"],
};

const PARAM: Record<keyof ReportFilters, string> = {
  from: "date_from",
  to: "date_to",
  areaId: "area_id",
  categoryId: "category_id",
  severityId: "severity_id",
  status: "status",
  recommendationType: "recommendation_type",
  recommendationStatus: "recommendation_status",
};

function query(type: ReportType, filters: ReportFilters) {
  const params = new URLSearchParams();
  for (const key of FILTERS_OF[type]) if (filters[key]) params.set(PARAM[key], filters[key]);
  return params.toString();
}

export const runReport = (type: ReportType, filters: ReportFilters): Promise<ApiResult<Report>> =>
  api<Report>(`/api/l3/reports/${type}?${query(type, filters)}`);

/** Where the browser downloads the whole report as a CSV file. */
export const exportUrl = (type: ReportType, filters: ReportFilters) => `/api/l3/reports/${type}/export?${query(type, filters)}`;

export const loadOptions = (): Promise<ApiResult<ReportOptions>> => api<ReportOptions>("/api/l3/reports/options");

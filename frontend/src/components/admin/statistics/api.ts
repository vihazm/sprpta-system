import { renewSession, send } from "#transport";
import { api, type ApiResult } from "@/lib/api-client";

// The call behind the Statistics and reports page, and Level 3's Statistics page, which reads the same figures. The API speaks snake_case and the components camelCase, so the
// conversion happens here and nowhere else.

export type Filters = {
  from: string; // yyyy-mm-dd, or "" for no limit
  to: string;
  areaId: string; // an id, or "" for all
  categoryId: string;
  severityId: string;
  mediumId: string;
};

export type CountRow = { key: string; count: number };
export type Option = { id: number; name: string };
/** A team is an area until the client defines one. */
export type Team = { area: string; total: number; closed: number; overdue: number; decided: number; decidedOnTime: number };
export type Stage = { targetDays: number | null; finished: number; onTime: number; averageDays: number | null };
export type TargetRow = { severity: string; forward: Stage; decide: Stage; close: Stage };

export type Statistics = {
  total: number;
  byStatus: CountRow[];
  byArea: CountRow[];
  byCategory: CountRow[];
  bySeverity: CountRow[];
  byMedium: CountRow[];
  byMonth: CountRow[];
  timeTargets: TargetRow[];
  overdue: { total: number; awaitingDecision: number; awaitingClose: number };
  teams: Team[];
  options: { areas: Option[]; categories: Option[]; severities: Option[]; mediums: Option[] };
};

type StageIn = { target_days: number | null; finished: number; on_time: number; average_days: number | null };

type StatisticsIn = {
  total: number;
  by_status: CountRow[];
  by_area: CountRow[];
  by_category: CountRow[];
  by_severity: CountRow[];
  by_medium: CountRow[];
  by_month: CountRow[];
  time_targets: { severity: string; forward: StageIn; decide: StageIn; close: StageIn }[];
  overdue: { total: number; awaiting_decision: number; awaiting_close: number };
  teams: { area: string; total: number; closed: number; overdue: number; decided: number; decided_on_time: number }[];
  options: Statistics["options"];
};

const toStage = (s: StageIn): Stage => ({
  targetDays: s.target_days,
  finished: s.finished,
  onTime: s.on_time,
  averageDays: s.average_days,
});

export const ADMIN_STATISTICS = "/api/admin/statistics";
export const L3_STATISTICS = "/api/l3/statistics";

function query(filters: Filters) {
  const params = new URLSearchParams();
  const set = (name: string, value: string) => value && params.set(name, value);
  set("date_from", filters.from);
  set("date_to", filters.to);
  set("area_id", filters.areaId);
  set("category_id", filters.categoryId);
  set("severity_id", filters.severityId);
  set("medium_id", filters.mediumId);
  return params;
}

/** The report as a PDF file, or null when it could not be made. */
export async function loadStatisticsPdf(filters: Filters): Promise<Blob | null> {
  const path = `${ADMIN_STATISTICS}/pdf?${query(filters)}`;
  try {
    let res = await send(path, "GET");
    if (res.status === 401 && (await renewSession())) res = await send(path, "GET");
    return res.ok ? await res.blob() : null;
  } catch {
    return null;
  }
}

export async function loadStatistics(filters: Filters, endpoint = ADMIN_STATISTICS): Promise<ApiResult<Statistics>> {
  const result = await api<StatisticsIn>(`${endpoint}?${query(filters)}`);
  if (!result.ok) return result;
  const body = result.data;
  return {
    ok: true,
    data: {
      total: body.total,
      byStatus: body.by_status,
      byArea: body.by_area,
      byCategory: body.by_category,
      bySeverity: body.by_severity,
      byMedium: body.by_medium,
      byMonth: body.by_month,
      timeTargets: body.time_targets.map((row) => ({
        severity: row.severity,
        forward: toStage(row.forward),
        decide: toStage(row.decide),
        close: toStage(row.close),
      })),
      overdue: {
        total: body.overdue.total,
        awaitingDecision: body.overdue.awaiting_decision,
        awaitingClose: body.overdue.awaiting_close,
      },
      teams: body.teams.map((t) => ({
        area: t.area,
        total: t.total,
        closed: t.closed,
        overdue: t.overdue,
        decided: t.decided,
        decidedOnTime: t.decided_on_time,
      })),
      options: body.options,
    },
  };
}

import { type ApiResult, api } from "@/lib/api-client";
import { mapData } from "@/components/l2/api";
import { type AppealIn, toAppeal } from "../appeals/api";
import type { PersonRating, RatedPersonType, RatingBand, RatingPage } from "../types";

// The calls behind the Ratings screens (UI-L3-09). The rating is worked out by the server from the decided
// complaints and verified commendations; the screens only read it.

export type RatingQuery = { search: string; personType: RatedPersonType | ""; band: RatingBand | ""; page: number };

type RowIn = {
  person_id: number;
  name: string;
  person_type: RatedPersonType;
  penalty: number;
  credits: number;
  score: number;
  band: RatingBand;
};

type PersonIn = {
  person_id: number;
  name: string;
  person_type: RatedPersonType;
  staff_number: string | null;
  score: number;
  band: RatingBand;
  penalty: number;
  credits: number;
  window_start: string;
  window_end: string;
  formula: {
    penalty_multiplier: number;
    credit_value: number;
    credit_cap: number;
    window_months: number;
    formula_version: number;
  };
  complaints: {
    complaint_id: number;
    reference_number: string | null;
    severity: string;
    outcome: PersonRating["complaints"][number]["outcome"];
    weight: number;
    decided_on: string;
  }[];
  pending: { complaint_id: number; reference_number: string | null; severity: string; status: string }[];
  commendations: { recommendation_id: number; title: string; verified_on: string }[];
  history: { computed_at: string; score: number; band: RatingBand; trigger: string; formula_version: number }[];
  appeals: AppealIn[];
};

export async function loadRatings(query: RatingQuery): Promise<ApiResult<RatingPage>> {
  const params = new URLSearchParams({ page: String(query.page) });
  if (query.search) params.set("search", query.search);
  if (query.personType) params.set("person_type", query.personType);
  if (query.band) params.set("band", query.band);
  const result = await api<{ items: RowIn[]; total: number; page: number; page_size: number }>(`/api/l3/ratings?${params}`);
  return mapData(result, (b) => ({
    items: b.items.map((r) => ({
      personId: r.person_id,
      name: r.name,
      personType: r.person_type,
      penalty: r.penalty,
      credits: r.credits,
      score: r.score,
      band: r.band,
    })),
    total: b.total,
    page: b.page,
    pageSize: b.page_size,
  }));
}

export async function loadPersonRating(id: number): Promise<ApiResult<PersonRating>> {
  return mapData(await api<PersonIn>(`/api/l3/ratings/${id}`), (p) => ({
    personId: p.person_id,
    name: p.name,
    personType: p.person_type,
    staffNumber: p.staff_number,
    score: p.score,
    band: p.band,
    penalty: p.penalty,
    credits: p.credits,
    windowStart: p.window_start,
    windowEnd: p.window_end,
    formula: {
      penaltyMultiplier: p.formula.penalty_multiplier,
      creditValue: p.formula.credit_value,
      creditCap: p.formula.credit_cap,
      windowMonths: p.formula.window_months,
      version: p.formula.formula_version,
    },
    complaints: p.complaints.map((c) => ({
      caseId: c.complaint_id,
      reference: c.reference_number,
      severity: c.severity,
      outcome: c.outcome,
      weight: c.weight,
      decidedOn: c.decided_on,
    })),
    pending: p.pending.map((c) => ({ caseId: c.complaint_id, reference: c.reference_number, severity: c.severity, status: c.status })),
    commendations: p.commendations.map((c) => ({ id: c.recommendation_id, title: c.title, verifiedOn: c.verified_on })),
    history: p.history.map((h) => ({ computedAt: h.computed_at, score: h.score, band: h.band, trigger: h.trigger, version: h.formula_version })),
    appeals: p.appeals.map(toAppeal),
  }));
}

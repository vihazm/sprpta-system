import { api } from "@/lib/api-client";

// The calls behind the Settings screen (UI-AD-12). The shapes keep the API's snake_case names: the forms send
// them back as they came, so converting them would only add a second set of names.

const BASE = "/api/admin/settings";

export type TimeTarget = {
  severity_id: number;
  name: string;
  forward_days: number;
  decide_days: number;
  close_days: number;
};

export type BandLimits = { excellent: number; good: number; needs_improvement: number };

export type Rating = {
  weights: { severity_id: number; name: string; weight: number }[];
  penalty_multiplier: number;
  credit_value: number;
  credit_cap: number;
  window_months: number;
  partial_factor: number;
  band_limits: BandLimits;
  formula_version: number;
};

export type Settings = { time_targets: TimeTarget[]; rating: Rating };

export function loadSettings() {
  return api<Settings>(BASE);
}

export function saveTimeTargets(targets: TimeTarget[]) {
  const body = targets.map(({ severity_id, forward_days, decide_days, close_days }) => ({
    severity_id,
    forward_days,
    decide_days,
    close_days,
  }));
  return api<Settings>(`${BASE}/time-targets`, { method: "PUT", body: { targets: body } });
}

// The formula version is not sent: the backend raises it when something changed.
export function saveRating(r: Rating) {
  return api<Settings>(`${BASE}/rating`, {
    method: "PUT",
    body: {
      weights: r.weights.map(({ severity_id, weight }) => ({ severity_id, weight })),
      penalty_multiplier: r.penalty_multiplier,
      credit_value: r.credit_value,
      credit_cap: r.credit_cap,
      window_months: r.window_months,
      partial_factor: r.partial_factor,
      band_limits: r.band_limits,
    },
  });
}

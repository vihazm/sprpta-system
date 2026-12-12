import type { PerformanceBand } from "./types";

// Colour is never the only signal: every band is also written out. The brand colours (#A50922, #790017, #F6F7F9,
// #FFFFFF, #202631) frame the screens; the band colours are muted so no one reads the list as a scoreboard.
export const BAND_LABEL: Record<PerformanceBand, string> = {
  excellent: "Excellent",
  good: "Good",
  satisfactory: "Satisfactory",
  needs_improvement: "Needs Improvement",
  critical: "Critical",
};

export const BAND_STYLE: Record<PerformanceBand, { chip: string; bar: string }> = {
  excellent: { chip: "bg-emerald-50 text-emerald-800", bar: "bg-emerald-600" },
  good: { chip: "bg-sky-50 text-sky-800", bar: "bg-sky-600" },
  satisfactory: { chip: "bg-slate-100 text-[#202631]", bar: "bg-slate-500" },
  needs_improvement: { chip: "bg-amber-50 text-amber-900", bar: "bg-amber-500" },
  critical: { chip: "bg-red-50 text-[#790017]", bar: "bg-[#A50922]" },
};

export const ROLE_LABEL = { driver: "Driver", conductor: "Conductor" } as const;

export const SORT_LABEL = {
  rank: "Rank (best first)",
  score_asc: "Score (lowest first)",
  name: "Name (A to Z)",
  complaints: "Most complaints received",
  violations: "Most confirmed violations",
} as const;

export const PERIODS = [
  { value: "all", label: "Whole policy period" },
  { value: "30", label: "Last 30 days" },
  { value: "90", label: "Last 90 days" },
  { value: "365", label: "Last 12 months" },
  { value: "custom", label: "Custom dates" },
] as const;

export type PeriodValue = (typeof PERIODS)[number]["value"];

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/** The start and end dates a preset period stands for. Reports only: the official score never changes with them. */
export function periodRange(period: PeriodValue, now: Date): { startDate: string; endDate: string } {
  if (period === "all" || period === "custom") return { startDate: "", endDate: "" };
  const start = new Date(now);
  start.setDate(start.getDate() - Number(period));
  return { startDate: iso(start), endDate: iso(now) };
}

export const when = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("en-GB", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "–";
export const day = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "–";

/**
 * Where "View Complaint" goes. This branch has no Level 1 complaint details page (it lives on the Level 1 feature
 * branch), so the link is off until that route is merged: set this to e.g. (id) => `/l1/complaints/${id}`.
 */
export const complaintHref: ((id: number) => string) | null = null;

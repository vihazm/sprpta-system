import { TIME_ZONE } from "@/components/dashboard/dates";

// The periods the Reports page offers. A period is two plain days, "2026-11-01" to "2026-11-30", both included,
// in Sri Lankan time: the same days the backend counts.

export type Period = { key: string; label: string; from: string; to: string };

const pad = (n: number) => String(n).padStart(2, "0");
const day = (y: number, m: number, d: number) => {
  const date = new Date(Date.UTC(y, m, d)); // month and day may overflow, which rolls over as wanted
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`;
};

/** Today in Sri Lankan time, as "2026-11-21". */
export function todayLocal(now: Date): string {
  return now.toLocaleDateString("en-CA", { timeZone: TIME_ZONE });
}

export function isDay(value: string | undefined): value is string {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [y, m, d] = value.split("-").map(Number);
  return day(y, m - 1, d) === value; // rejects 2026-02-31
}

export function presets(today: string): Period[] {
  const [y, m] = today.split("-").map(Number);
  const month = m - 1;
  const quarter = Math.floor(month / 3) * 3;
  return [
    { key: "this-month", label: "This month", from: day(y, month, 1), to: today },
    { key: "last-month", label: "Last month", from: day(y, month - 1, 1), to: day(y, month, 0) },
    { key: "this-quarter", label: "This quarter", from: day(y, quarter, 1), to: today },
    { key: "last-quarter", label: "Last quarter", from: day(y, quarter - 3, 1), to: day(y, quarter, 0) },
  ];
}

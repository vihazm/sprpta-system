import type { HandledCase, HandledQuery } from "./types";

/** What My Work shows first: everything, the latest work on top. */
export const FIRST_VIEW: HandledQuery = { show: null, action: "", period: "all", search: "", sort: "newest", page: 1 };

export const SHOW: { value: HandledQuery["show"]; count: "all" | "waiting" | "closed" | "noProof"; label: string }[] = [
  { value: null, count: "all", label: "All" },
  { value: "waiting", count: "waiting", label: "Awaiting approval" },
  { value: "closed", count: "closed", label: "Closed" },
  { value: "no_proof", count: "noProof", label: "No proof yet" },
];

export const SORTS: { value: HandledQuery["sort"]; label: string }[] = [
  { value: "newest", label: "Latest work first" },
  { value: "oldest", label: "Oldest work first" },
  { value: "approved", label: "Latest approval first" },
  { value: "reference", label: "Case ID" },
];

export const PERIODS: { value: HandledQuery["period"]; label: string }[] = [
  { value: "all", label: "Any time" },
  { value: "month", label: "This month" },
  { value: "last_month", label: "Last month" },
  { value: "year", label: "This year" },
];

export const ACTIONS = [
  { value: "", label: "Every action" },
  { value: "warning", label: "Warning" },
  { value: "fine", label: "Fine" },
  { value: "suspension", label: "Suspension" },
  { value: "legal_action", label: "Legal action" },
  { value: "no_action", label: "No action" },
];

const month = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { timeZone: "Asia/Colombo", month: "long", year: "numeric" });

/** The cases under month headings that follow the chosen order. Sorted by case ID there are no months to show. */
export function byMonth(items: HandledCase[], sort: HandledQuery["sort"]): { heading: string; items: HandledCase[] }[] {
  const groups: { heading: string; items: HandledCase[] }[] = [];
  for (const c of items) {
    let heading = "";
    if (sort === "approved") heading = c.approvedOn ? `Approved in ${month(c.approvedOn)}` : "Not approved yet";
    else if (sort !== "reference") heading = month(c.carriedOutOn);
    const last = groups.at(-1);
    if (last?.heading === heading) last.items.push(c);
    else groups.push({ heading, items: [c] });
  }
  return groups;
}

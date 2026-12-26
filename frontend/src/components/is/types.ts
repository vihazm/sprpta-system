// What the ground staff portal shows. The API speaks snake_case; api.ts converts it to this.

export type ProofFile = { id: number; fileName: string; mimeType: string; sizeBytes: number };

/** The close-by target of a case whose work is still to be done. Days are calendar days, negative once past. */
export type CloseBy = { at: string; daysLeft: number; overdue: boolean; dueSoon: boolean };

export type IsCase = {
  id: number;
  reference: string;
  subject: string | null;
  status: "awaiting_implementation" | "done_awaiting_approval" | "closed";
  statusLabel: string;
  action: string; // what was decided: Warning, Fine, Suspension...
  instruction: string; // what the staff must do
  about: string | null;
  vehicle: string | null;
  routeStand: string | null;
  area: string | null;
  closeBy: CloseBy | null;
  hasDocument: boolean;
  canMarkDone: boolean;
  done: {
    doneBy: string;
    carriedOutOn: string;
    note: string;
    proof: ProofFile[];
    approved: boolean;
    approvedOn: string | null;
  } | null;
  canAddProof: boolean;
};

/** One row of My Work. */
export type HandledCase = {
  id: number;
  reference: string;
  subject: string | null;
  status: "done_awaiting_approval" | "closed";
  statusLabel: string;
  action: string;
  vehicle: string | null;
  area: string | null;
  carriedOutOn: string;
  approvedOn: string | null;
  proofFiles: number;
};

export type HandledCounts = { all: number; waiting: number; closed: number; noProof: number };

export type HandledPage = {
  items: HandledCase[];
  total: number;
  page: number;
  pageSize: number;
  counts: HandledCounts; // within the search, action and period chosen
  overall: HandledCounts; // everything this person handled
  thisMonth: number;
  months: { month: string; cases: number }[]; // "2026-12", the latest first
};

export type HandledQuery = {
  show: "waiting" | "closed" | "no_proof" | null;
  action: string; // "" for every action
  period: "all" | "month" | "last_month" | "year";
  search: string;
  sort: "newest" | "oldest" | "approved" | "reference";
  page: number;
};

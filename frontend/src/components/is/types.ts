// What the ground staff portal shows. The API speaks snake_case; api.ts converts it to this.

export type ProofFile = { id: number; fileName: string; mimeType: string; sizeBytes: number };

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
  canMarkDone: boolean;
  done: {
    doneBy: string;
    carriedOutOn: string;
    note: string;
    proof: ProofFile[];
    approved: boolean;
  } | null;
  canAddProof: boolean;
};

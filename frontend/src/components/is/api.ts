import { api, type ApiResult } from "@/lib/api-client";
import type { IsCase, ProofFile } from "./types";

// The calls behind the ground staff portal. The API speaks snake_case and the components camelCase, so the
// conversion happens here and nowhere else.

const CASES = "/api/is/cases";

type ApiProof = { id: number; file_name: string; mime_type: string; size_bytes: number };
type ApiCase = {
  id: number;
  reference_number: string;
  subject: string | null;
  status: IsCase["status"];
  status_label: string;
  action: string;
  instruction: string;
  about: string | null;
  vehicle: string | null;
  route_stand: string | null;
  area: string | null;
  can_mark_done: boolean;
  done: { done_by: string; carried_out_on: string; note: string; proof: ApiProof[]; approved: boolean } | null;
  can_add_proof: boolean;
};

const toProof = (p: ApiProof): ProofFile => ({ id: p.id, fileName: p.file_name, mimeType: p.mime_type, sizeBytes: p.size_bytes });

function toCase(c: ApiCase): IsCase {
  return {
    id: c.id,
    reference: c.reference_number,
    subject: c.subject,
    status: c.status,
    statusLabel: c.status_label,
    action: c.action,
    instruction: c.instruction,
    about: c.about,
    vehicle: c.vehicle,
    routeStand: c.route_stand,
    area: c.area,
    canMarkDone: c.can_mark_done,
    done: c.done && {
      doneBy: c.done.done_by,
      carriedOutOn: c.done.carried_out_on,
      note: c.done.note,
      proof: c.done.proof.map(toProof),
      approved: c.done.approved,
    },
    canAddProof: c.can_add_proof,
  };
}

function mapData<A, B>(result: ApiResult<A>, convert: (data: A) => B): ApiResult<B> {
  return result.ok ? { ok: true, data: convert(result.data) } : result;
}

/** Finds a case by its ID: "123", "000123" and "SPRPTA-2026-000123" all work. */
export async function searchCase(text: string): Promise<ApiResult<IsCase>> {
  return mapData(await api<ApiCase>(`${CASES}/search?q=${encodeURIComponent(text)}`), toCase);
}

/** Records that the action was carried out. The case then waits for the officer's approval. */
export async function markDone(id: number, done: { note: string; carriedOutOn: string }): Promise<ApiResult<IsCase>> {
  const body = { note: done.note, carried_out_on: done.carriedOutOn };
  return mapData(await api<ApiCase>(`${CASES}/${id}/done`, { method: "POST", body }), toCase);
}

export async function uploadProof(id: number, file: File): Promise<ApiResult<ProofFile>> {
  const body = new FormData();
  body.append("file", file);
  return mapData(await api<ApiProof>(`${CASES}/${id}/proof`, { method: "POST", body }), toProof);
}

export async function loadCase(id: number): Promise<ApiResult<IsCase>> {
  return mapData(await api<ApiCase>(`${CASES}/${id}`), toCase);
}

/** Where the browser opens a proof file. */
export const proofUrl = (caseId: number, fileId: number) => `${CASES}/${caseId}/proof/${fileId}`;

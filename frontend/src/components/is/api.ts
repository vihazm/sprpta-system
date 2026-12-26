import { renewSession, send } from "#transport";
import { api, type ApiResult } from "@/lib/api-client";
import type { HandledCase, HandledCounts, HandledPage, HandledQuery, IsCase, ProofFile } from "./types";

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
  close_by: { at: string; days_left: number; overdue: boolean; due_soon: boolean } | null;
  has_document: boolean;
  can_mark_done: boolean;
  done: { done_by: string; carried_out_on: string; note: string; proof: ApiProof[]; approved: boolean; approved_on: string | null } | null;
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
    closeBy: c.close_by && {
      at: c.close_by.at,
      daysLeft: c.close_by.days_left,
      overdue: c.close_by.overdue,
      dueSoon: c.close_by.due_soon,
    },
    hasDocument: c.has_document,
    canMarkDone: c.can_mark_done,
    done: c.done && {
      doneBy: c.done.done_by,
      carriedOutOn: c.done.carried_out_on,
      note: c.done.note,
      proof: c.done.proof.map(toProof),
      approved: c.done.approved,
      approvedOn: c.done.approved_on,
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

type ApiCounts = { all: number; waiting: number; closed: number; no_proof: number };
type ApiHandled = {
  items: {
    id: number;
    reference_number: string;
    subject: string | null;
    status: HandledCase["status"];
    status_label: string;
    action: string;
    vehicle: string | null;
    area: string | null;
    carried_out_on: string;
    approved_on: string | null;
    proof_files: number;
  }[];
  total: number;
  page: number;
  page_size: number;
  counts: ApiCounts;
  overall: ApiCounts;
  this_month: number;
  months: HandledPage["months"];
};

const toCounts = (c: ApiCounts): HandledCounts => ({ all: c.all, waiting: c.waiting, closed: c.closed, noProof: c.no_proof });

/** The cases the signed-in staff member marked done. */
export async function listHandled(query: HandledQuery): Promise<ApiResult<HandledPage>> {
  const params = new URLSearchParams({ period: query.period, sort: query.sort, page: String(query.page) });
  if (query.show) params.set("show", query.show);
  if (query.action) params.set("action", query.action);
  if (query.search) params.set("search", query.search);
  return mapData(await api<ApiHandled>(`${CASES}/handled?${params}`), (p) => ({
    items: p.items.map((c) => ({
      id: c.id,
      reference: c.reference_number,
      subject: c.subject,
      status: c.status,
      statusLabel: c.status_label,
      action: c.action,
      vehicle: c.vehicle,
      area: c.area,
      carriedOutOn: c.carried_out_on,
      approvedOn: c.approved_on,
      proofFiles: c.proof_files,
    })),
    total: p.total,
    page: p.page,
    pageSize: p.page_size,
    counts: toCounts(p.counts),
    overall: toCounts(p.overall),
    thisMonth: p.this_month,
    months: p.months,
  }));
}

/** A PDF from the server, or null when it could not be read. */
async function loadPdf(path: string): Promise<Blob | null> {
  try {
    let res = await send(path, "GET");
    if (res.status === 401 && (await renewSession())) res = await send(path, "GET");
    return res.ok ? await res.blob() : null;
  } catch {
    return null;
  }
}

/** The PDF Level 2 or 3 made for this case. */
export const loadSolutionDocument = (id: number) => loadPdf(`${CASES}/${id}/solution-document`);

/** One month of the signed-in person's work, for example "2026-12". */
export const loadWorkSummary = (month: string) => loadPdf(`${CASES}/handled/summary?month=${month}`);

/** Where the browser opens a proof file. */
export const proofUrl = (caseId: number, fileId: number) => `${CASES}/${caseId}/proof/${fileId}`;

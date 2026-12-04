import { api, type ApiResult } from "@/lib/api-client";
import type {
  ComplaintFields,
  Outcome,
  PortalAttachment,
  PortalComplaint,
  PortalOptions,
  PortalSuggestion,
  PortalVehicle,
  SuggestionFields,
} from "./types";

// The calls behind the complainant portal. The API speaks snake_case and the components camelCase, so the
// conversion happens here and nowhere else.

const COMPLAINTS = "/api/cp/complaints";

type ApiComplaint = {
  id: number;
  reference_number: string | null;
  subject: string;
  complaint_date: string | null;
  submitted_at: string;
  step: PortalComplaint["step"];
  status_label: string;
  outcome: Outcome;
  step_dates: (string | null)[];
  target_name: string | null;
  category_name: string | null;
  area_name: string | null;
  route_stand_name: string | null;
  vehicle_number: string | null;
  description: string | null;
  attachments: { id: number; file_name: string; mime_type: string; size_bytes: number }[];
  can_delete: boolean;
};

type ApiAttachment = ApiComplaint["attachments"][number];

function toAttachment(a: ApiAttachment): PortalAttachment {
  return { id: a.id, fileName: a.file_name, mimeType: a.mime_type, sizeBytes: a.size_bytes };
}

function toComplaint(c: ApiComplaint): PortalComplaint {
  return {
    id: c.id,
    referenceNumber: c.reference_number,
    subject: c.subject,
    complaintDate: c.complaint_date,
    submittedAt: c.submitted_at,
    step: c.step,
    statusLabel: c.status_label,
    outcome: c.outcome,
    stepDates: c.step_dates,
    targetName: c.target_name,
    categoryName: c.category_name,
    areaName: c.area_name,
    routeStandName: c.route_stand_name,
    vehicleNumber: c.vehicle_number,
    description: c.description,
    attachments: c.attachments.map(toAttachment),
    canDelete: c.can_delete,
  };
}

function mapData<A, B>(result: ApiResult<A>, convert: (data: A) => B): ApiResult<B> {
  return result.ok ? { ok: true, data: convert(result.data) } : result;
}

export async function loadComplaints(): Promise<ApiResult<PortalComplaint[]>> {
  return mapData(await api<ApiComplaint[]>(COMPLAINTS), (rows) => rows.map(toComplaint));
}

export async function loadOptions(): Promise<ApiResult<PortalOptions>> {
  const result = await api<{
    areas: PortalOptions["areas"];
    targets: PortalOptions["targets"];
    categories: { id: number; name: string; target_ids: number[] }[];
    routes_stands: { id: number; name: string; kind: string; area_id: number | null }[];
  }>(`${COMPLAINTS}/options`);
  return mapData(result, (o) => ({
    areas: o.areas,
    targets: o.targets,
    categories: o.categories.map((c) => ({ id: c.id, name: c.name, targetIds: c.target_ids })),
    routesStands: o.routes_stands.map((p) => ({ id: p.id, name: p.name, kind: p.kind, areaId: p.area_id })),
  }));
}

export async function submitComplaint(fields: ComplaintFields): Promise<ApiResult<PortalComplaint>> {
  const result = await api<ApiComplaint>(COMPLAINTS, {
    method: "POST",
    body: {
      complaint_date: fields.complaintDate,
      target_type_id: fields.targetTypeId,
      subject: fields.subject.trim(),
      vehicle_number: fields.vehicleNumber.trim() || null,
      area_id: fields.areaId,
      route_stand_id: fields.routeStandId,
      category_id: fields.categoryId,
      description: fields.description.trim(),
    },
  });
  return mapData(result, toComplaint);
}

// ---------------------------------------------------------------- deleting, files and vehicle suggestions

/** Deletes a complaint Level 1 has not checked yet. The record itself stays in the database. */
export function deleteComplaint(id: number) {
  return api<null>(`${COMPLAINTS}/${id}`, { method: "DELETE" });
}

export async function uploadFile(id: number, file: File): Promise<ApiResult<PortalAttachment>> {
  const body = new FormData();
  body.append("file", file);
  return mapData(await api<ApiAttachment>(`${COMPLAINTS}/${id}/attachments`, { method: "POST", body }), toAttachment);
}

export function removeFile(id: number, fileId: number) {
  return api<null>(`${COMPLAINTS}/${id}/attachments/${fileId}`, { method: "DELETE" });
}

/** Where the browser can show or open an uploaded file. Only the owner of the complaint is let in. */
export const fileUrl = (id: number, fileId: number) => `${COMPLAINTS}/${id}/attachments/${fileId}/file`;

/** Vehicle numbers that start with what has been typed so far. */
export async function searchVehicles(text: string): Promise<ApiResult<PortalVehicle[]>> {
  const result = await api<{ vehicle_number: string; vehicle_type: string; area_id: number; area_name: string }[]>(
    `${COMPLAINTS}/lookup/vehicles?q=${encodeURIComponent(text)}`,
  );
  return mapData(result, (rows) =>
    rows.map((v) => ({ vehicleNumber: v.vehicle_number, vehicleType: v.vehicle_type, areaId: v.area_id, areaName: v.area_name })),
  );
}

// ---------------------------------------------------------------- suggestions and commendations

const SUGGESTIONS = "/api/cp/suggestions";

type ApiSuggestion = {
  id: number;
  recommendation_type: PortalSuggestion["kind"];
  title: string;
  details: string;
  person_note: string | null;
  submitted_at: string;
  step: PortalSuggestion["step"];
  status_label: string;
  outcome: PortalSuggestion["outcome"];
  step_dates: (string | null)[];
  can_delete: boolean;
};

function toSuggestion(s: ApiSuggestion): PortalSuggestion {
  return {
    id: s.id,
    kind: s.recommendation_type,
    title: s.title,
    details: s.details,
    personNote: s.person_note,
    submittedAt: s.submitted_at,
    step: s.step,
    statusLabel: s.status_label,
    outcome: s.outcome,
    stepDates: s.step_dates,
    canDelete: s.can_delete,
  };
}

export async function loadSuggestions(): Promise<ApiResult<PortalSuggestion[]>> {
  return mapData(await api<ApiSuggestion[]>(SUGGESTIONS), (rows) => rows.map(toSuggestion));
}

export async function submitSuggestion(fields: SuggestionFields): Promise<ApiResult<PortalSuggestion>> {
  const commendation = fields.kind === "commendation";
  const result = await api<ApiSuggestion>(SUGGESTIONS, {
    method: "POST",
    body: {
      recommendation_type: fields.kind,
      title: fields.title.trim(),
      details: fields.details.trim(),
      person_note: commendation ? fields.personNote.trim() || null : null,
    },
  });
  return mapData(result, toSuggestion);
}

/** Deletes a suggestion Level 1 has not checked yet. The record itself stays in the database. */
export function deleteSuggestion(id: number) {
  return api<null>(`${SUGGESTIONS}/${id}`, { method: "DELETE" });
}

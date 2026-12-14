import { api } from "@/lib/api-client";

// The calls behind the AI-assisted intake. They only read and suggest: nothing is saved by them.

const BASE = "/api/l1/analysis";

export type Language = "English" | "Sinhala" | "Tamil" | "Mixed" | "Unknown";

export type Analysis = {
  engine: string; // "rule-based" = patterns and word lists, not a trained model
  status: "completed" | "partial";
  language: Language;
  summary: string;
  extracted: {
    bus_number: string | null;
    incident_date: string | null;
    incident_time: string | null;
    mobile: string | null;
    email: string | null;
    fare: string | null;
    subject: string | null;
  };
  category: { value: string; category_id: number | null; basis: string[] } | null;
  missing: string[];
  conflicts: string[];
  evidence: { field: string; quote: string; start: number; end: number }[];
  text: string;
};

export type EmailAnalysis = {
  sender: string | null;
  subject: string | null;
  received: string | null;
  message_id: string | null;
  attachments: { name: string; content_type: string; size: number }[];
  body: string;
  analysis: Analysis;
};

export type ImageAnalysis = { file_name: string; size: number; warnings: string[]; analysis: Analysis };

export type VoiceAnalysis = {
  file_name: string;
  size: number;
  duration_seconds: number | null;
  language: string | null;
  transcript: string;
  warnings: string[];
  analysis: Analysis;
};

export type EngineStatus = { engine: string; text: boolean; email: boolean; image: boolean; voice?: boolean };

export const loadEngineStatus = () => api<EngineStatus>(`${BASE}/status`);
export const analyzeText = (text: string) => api<Analysis>(`${BASE}/text`, { method: "POST", body: { text } });

export function analyzeEmail(source: { file?: File; raw?: string }) {
  const body = new FormData();
  if (source.file) body.append("file", source.file);
  else body.append("raw", source.raw ?? "");
  return api<EmailAnalysis>(`${BASE}/email`, { method: "POST", body });
}

export function analyzeVoice(file: File, consent: boolean) {
  const body = new FormData();
  body.append("file", file);
  body.append("consent", String(consent));
  return api<VoiceAnalysis>(`${BASE}/voice`, { method: "POST", body });
}

export function analyzeImage(file: File) {
  const body = new FormData();
  body.append("file", file);
  return api<ImageAnalysis>(`${BASE}/image`, { method: "POST", body });
}

// ---------------------------------------------------------------- stored intake (POST /api/l1/intake/*)

export type Intake = {
  intake_id: number;
  source_type: "text" | "image" | "email";
  processing_status: "pending" | "completed" | "partial" | "failed";
  detected_language: string | null;
  review_required: boolean;
  extraction_version: number;
  extracted_data: Record<string, string | number | null>;
  missing_fields: string[];
  conflicting_fields: string[];
  field_sources: Record<string, string>;
  warnings: string[];
  original_text: string;
  source_meta: {
    sender?: string | null;
    subject?: string | null;
    date_header?: string | null;
    attachments?: { name: string; content_type: string; size: number }[];
  } | null;
  corrections: Record<string, { value: string | null; original: string | null; corrected_at: string }>;
  complaint_id: number | null;
};

const INTAKE = "/api/l1/intake";

export const createTextIntake = (text: string, mediumId: number | null) =>
  api<Intake>(`${INTAKE}/text`, { method: "POST", body: { text, medium_id: mediumId } });

export function createEmailIntake(source: { file?: File; raw?: string }, mediumId: number | null) {
  const body = new FormData();
  if (source.file) body.append("file", source.file);
  else body.append("raw", source.raw ?? "");
  if (mediumId) body.append("medium_id", String(mediumId));
  return api<Intake>(`${INTAKE}/email`, { method: "POST", body });
}

export const reanalyzeIntake = (id: number) => api<Intake>(`${INTAKE}/${id}/reanalyze`, { method: "POST" });

export const sendCorrections = (id: number, corrections: { field: string; value: string | null }[]) =>
  api<Intake>(`${INTAKE}/${id}/feedback`, { method: "POST", body: { corrections } });

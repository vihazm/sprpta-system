"use client";

import { muted } from "@/components/dashboard/ui";
import type { Intake } from "./api";

const LABEL: Record<string, string> = {
  bus_number: "Bus number",
  incident_date: "Incident date",
  incident_time: "Incident time",
  contact_number: "Contact number",
  email: "Email address",
  fare_amount: "Fare",
  incident_location: "Location",
  complaint_against: "Complaint against",
  category_id: "Category",
};

// The original complaint, read-only, beside the form. Evidence quotes show where each suggested value came from.
export function OriginalSourceDrawer({ intake, ocrText, onClose }: { intake: Intake; ocrText?: string; onClose: () => void }) {
  const meta = intake.source_meta;
  const quotes = Object.entries(intake.field_sources);
  return (
    <aside
      aria-label="Original source"
      className="fixed inset-y-0 right-0 z-40 flex w-[min(28rem,100vw)] flex-col gap-3 overflow-y-auto border-l border-[#E5E7EB] bg-white p-5 shadow-[-12px_0_32px_-24px_rgba(0,0,0,0.4)]"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="m-0 text-[1rem] font-extrabold text-ink">Original source</h2>
        <button type="button" onClick={onClose} className="focus-ring cursor-pointer rounded-full border border-[#E5E7EB] px-3 py-1 text-[0.78rem] font-bold hover:border-crimson">Close</button>
      </div>
      <p className={muted}>Read-only. This is exactly what was received.</p>

      {intake.source_type === "email" && meta && (
        <dl className="m-0 grid gap-1 text-[0.82rem]">
          <div><dt className={muted}>From</dt><dd className="m-0 break-words font-semibold">{meta.sender ?? "–"}</dd></div>
          <div><dt className={muted}>Subject</dt><dd className="m-0 break-words font-semibold">{meta.subject ?? "–"}</dd></div>
          <div><dt className={muted}>Email received (not the incident date)</dt><dd className="m-0 font-semibold">{meta.date_header ? new Date(meta.date_header).toLocaleString() : "–"}</dd></div>
          <div><dt className={muted}>Attachments</dt><dd className="m-0 font-semibold">{meta.attachments?.length ? meta.attachments.map((a) => a.name).join(", ") : "None"}</dd></div>
        </dl>
      )}

      <p className="m-0 max-h-[40vh] overflow-auto whitespace-pre-wrap break-words rounded-[0.7rem] bg-field p-3 text-[0.84rem] text-ink">
        {intake.source_type === "email" ? String(intake.extracted_data.description ?? intake.original_text) : ocrText || intake.original_text}
      </p>

      {quotes.length > 0 && (
        <div>
          <p className="m-0 mb-1 text-[0.78rem] font-bold text-ink">Where the suggestions came from</p>
          <ul className="m-0 grid list-none gap-1 p-0 text-[0.8rem]">
            {quotes.map(([field, quote]) => (
              <li key={field}><span className="font-bold">{LABEL[field] ?? field}</span>: “{quote}”</li>
            ))}
          </ul>
        </div>
      )}
      {intake.warnings.length > 0 && (
        <ul className="m-0 list-disc pl-5 text-[0.8rem] text-amber-800">{intake.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
      )}
    </aside>
  );
}

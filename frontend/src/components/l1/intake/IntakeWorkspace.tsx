"use client";

import { useEffect, useState } from "react";
import { PillButton, muted } from "@/components/dashboard/ui";
import { textareaClass } from "@/components/dashboard/controls";
import type { ComplaintFields, Option } from "@/components/l1/entry/types";
import { notify } from "@/lib/notify";
import {
  analyzeImage,
  analyzeVoice,
  createEmailIntake,
  createTextIntake,
  loadEngineStatus,
  reanalyzeIntake,
  type EngineStatus,
  type Intake,
} from "./api";
import { EmailImportDialog } from "./EmailImportDialog";
import { ImageComplaintUpload, imageProblem } from "./ImageComplaintUpload";
import { VoiceComplaintInput, voiceProblem } from "./VoiceComplaintInput";
import { OriginalSourceDrawer } from "./OriginalSourceDrawer";
import { TextComplaintInput } from "./TextComplaintInput";

export type Prefill = { id: number; values: Partial<ComplaintFields> };
type Source = "Text" | "Image" | "Voice" | "Email";
type Banner = { tone: "ok" | "warn" | "crit"; text: string; items?: string[] } | null;

const FIELD_LABEL: Record<string, string> = {
  bus_number: "Bus number",
  incident_date: "Incident date",
  incident_time: "Incident time",
  contact_number: "Contact number",
  complainant_name: "Complainant name",
  category_id: "Category",
};

export function intakeValues(intake: Intake): Partial<ComplaintFields> {
  const d = intake.extracted_data;
  const text = (key: string) => (typeof d[key] === "string" ? (d[key] as string) : "");
  return {
    subject: text("subject"),
    description: text("description"),
    vehicleNumber: text("bus_number"),
    date: text("incident_date"),
    incidentTime: text("incident_time"),
    incidentLocation: text("incident_location"),
    name: text("complainant_name"),
    mobile: text("contact_number"),
    email: text("email"),
    categoryId: typeof d.category_id === "number" ? d.category_id : null,
    severityId: typeof d.severity_id === "number" ? d.severity_id : null,
    targetId: typeof d.target_type_id === "number" ? d.target_type_id : null,
    reportedDriver: text("reported_driver_name"),
    reportedConductor: text("reported_conductor_name"),
    reportedOwner: text("reported_owner_name"),
    reportedOrigin: text("origin"),
    reportedDestination: text("destination"),
    reportedFare: typeof d.fare_amount === "number" ? String(d.fare_amount) : "",
    ticketNumber: text("ticket_number"),
    specialNotes: text("special_notes"),
  };
}

const tone = { ok: "border-emerald-200 bg-emerald-50 text-emerald-900", warn: "border-amber-200 bg-amber-50 text-amber-900", crit: "border-red-200 bg-red-50 text-red-800" };

// The three ways a complaint can arrive, in one place. Text and email are stored and read by the server; the officer
// reviews what was filled in. Nothing is registered, forwarded or rejected from here.
export function IntakeWorkspace({
  mediums,
  onPrefill,
  onIntake,
  onManual,
}: {
  mediums: Option[];
  onPrefill: (prefill: Prefill) => void;
  onIntake: (intake: Intake | null) => void;
  onManual: () => void;
}) {
  const [source, setSource] = useState<Source>("Text");
  const [text, setText] = useState("");
  const [image, setImage] = useState<File | null>(null);
  const [ocrText, setOcrText] = useState("");
  const [voice, setVoice] = useState<File | null>(null);
  const [consent, setConsent] = useState(false);
  const [mediumId, setMediumId] = useState<number | null>(null);
  const [engine, setEngine] = useState<EngineStatus | null>(null);
  const [intake, setIntake] = useState<Intake | null>(null);
  const [readText, setReadText] = useState(""); // the text the stored intake was made from
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<Banner>(null);
  const [emailOpen, setEmailOpen] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const [offered, setOffered] = useState(0);

  useEffect(() => {
    let current = true;
    void loadEngineStatus().then((r) => current && r.ok && setEngine(r.data));
    return () => {
      current = false;
    };
  }, []);

  const hasInput = source === "Text" ? text.trim().length > 0 : source === "Image" ? image !== null : source === "Voice" ? voice !== null && consent : intake?.source_type === "email";

  function show(result: Intake) {
    setIntake(result);
    onIntake(result);
    setSource(result.source_type === "email" ? "Email" : source);
    const id = offered + 1;
    setOffered(id);
    onPrefill({ id, values: intakeValues(result) }); // the form fills only its empty fields
    const labels = result.missing_fields.map((f) => FIELD_LABEL[f] ?? f);
    if (result.processing_status === "completed" && result.conflicting_fields.length === 0) {
      setBanner({ tone: "ok", text: "Complaint details filled. Please review before continuing." });
      notify.success("Complaint details filled", "Please review before continuing.");
    } else {
      setBanner({
        tone: "warn",
        text: labels.length ? "Some information requires your attention. Please complete the missing fields." : "Some information requires your attention.",
        items: [...labels, ...result.conflicting_fields],
      });
    }
  }

  function fail(message: string, status?: number) {
    setBanner({
      tone: "crit",
      text: status === 409 ? "This email has already been imported." : message || "Unable to analyze. Try again or enter manually.",
    });
  }

  async function analyzeTextSource(value: string) {
    // The same source is read again as a new version of the same intake; a changed text is a new source.
    const same = intake && intake.source_type === "text" && value === readText;
    const result = same ? await reanalyzeIntake(intake.intake_id) : await createTextIntake(value, mediumId);
    if (!result.ok) return fail(result.message, result.status);
    setReadText(value);
    show(result.data);
  }

  async function analyze() {
    if (busy) return;
    setBusy(true);
    setBanner(null);
    try {
      if (source === "Text") return await analyzeTextSource(text);
      if (source === "Email" && intake?.source_type === "email") {
        const result = await reanalyzeIntake(intake.intake_id);
        return result.ok ? show(result.data) : fail(result.message, result.status);
      }
      if (source === "Voice") {
        if (engine && !engine.voice) {
          return setBanner({ tone: "warn", text: "Voice transcription is unavailable on this server. Type the complaint, or enter the details manually." });
        }
        if (!consent) return setBanner({ tone: "crit", text: "Confirm that the caller agreed to be recorded." });
        const problem = voice && voiceProblem(voice);
        if (!voice || problem) return setBanner({ tone: "crit", text: problem ?? "Choose or record a recording first." });
        const result = await analyzeVoice(voice, consent);
        if (!result.ok) return fail(result.message, result.status);
        setOcrText(result.data.transcript);
        return setBanner({ tone: "warn", text: ["Text was heard in the recording. Check it against the recording below, then choose Analyze Extracted Text.", ...result.data.warnings].join(" ") });
      }
      if (source === "Image") {
        if (engine && !engine.image) {
          return setBanner({ tone: "warn", text: "Automatic image reading is unavailable. You can attach the image and enter complaint details manually." });
        }
        const problem = image && imageProblem(image);
        if (!image || problem) return setBanner({ tone: "crit", text: problem ?? "Choose an image first." });
        const result = await analyzeImage(image);
        if (!result.ok) return fail(result.message, result.status);
        setOcrText(result.data.analysis.text);
        return setBanner({ tone: "warn", text: "Text was read from the image. Check it below, then choose Analyze Extracted Text." });
      }
    } finally {
      setBusy(false);
    }
  }

  async function importEmail(sourceInput: { file?: File; raw?: string }) {
    setBusy(true);
    setBanner(null);
    const result = await createEmailIntake(sourceInput, mediumId);
    setBusy(false);
    if (!result.ok) {
      setEmailOpen(false);
      return fail(result.message, result.status);
    }
    setEmailOpen(false);
    show(result.data);
  }

  function clear() {
    setText("");
    setImage(null);
    setOcrText("");
    setVoice(null);
    setConsent(false);
    setIntake(null);
    setReadText("");
    setBanner(null);
    setConfirmClear(false);
    setDrawer(false);
    onIntake(null);
  }

  const emailMeta = intake?.source_type === "email" ? intake.source_meta : null;
  const small = "focus-ring cursor-pointer text-[0.78rem] font-bold text-crimson-hover hover:underline";

  return (
    <section aria-label="Complaint input" className="flex flex-col gap-4 rounded-[1rem] border border-[#E5E7EB] bg-white p-5">
      <div>
        <h2 className="m-0 text-[1.05rem] font-extrabold text-ink">Complaint input</h2>
        <p className={muted}>Paste the complaint, upload an image, add a voice recording or import an email, then choose Analyze Complaint. Or enter it manually.</p>
      </div>

      <div role="group" aria-label="Input method" className="flex gap-2 lg:hidden">
        {(["Text", "Image", "Voice", "Email"] as const).map((k) => (
          <button key={k} type="button" aria-pressed={source === k} onClick={() => setSource(k)} className={`focus-ring h-9 cursor-pointer rounded-full border-[1.5px] px-4 text-[0.8rem] font-bold ${source === k ? "border-crimson bg-crimson text-white" : "border-[#E5E7EB] bg-white"}`}>
            {k}
          </button>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-[3fr_1fr_1fr_1fr]">
        <div className={source === "Text" ? "" : "max-lg:hidden"}>
          <TextComplaintInput text={text} onText={(v) => { setText(v); setSource("Text"); }} mediums={mediums} mediumId={mediumId} onMedium={setMediumId} />
        </div>
        <div className={source === "Image" ? "" : "max-lg:hidden"}>
          <ImageComplaintUpload file={image} onFile={(f) => { setImage(f); setSource("Image"); }} available={engine ? engine.image : null} />
        </div>
        <div className={source === "Voice" ? "" : "max-lg:hidden"}>
          <VoiceComplaintInput file={voice} onFile={(f) => { setVoice(f); setSource("Voice"); }} consent={consent} onConsent={setConsent} available={engine ? !!engine.voice : null} />
        </div>
        <div className={`flex flex-col gap-2 ${source === "Email" ? "" : "max-lg:hidden"}`}>
          <p className="m-0 text-[0.88rem] font-extrabold text-ink">Email complaint</p>
          <PillButton onClick={() => { setSource("Email"); setEmailOpen(true); }}>Import Email</PillButton>
          {emailMeta && (
            <dl className="m-0 grid gap-1 text-[0.78rem]">
              <div><dt className={muted}>From</dt><dd className="m-0 break-words font-semibold">{emailMeta.sender ?? "–"}</dd></div>
              <div><dt className={muted}>Subject</dt><dd className="m-0 break-words font-semibold">{emailMeta.subject ?? "–"}</dd></div>
              <div><dt className={muted}>Received</dt><dd className="m-0 font-semibold">{emailMeta.date_header ? new Date(emailMeta.date_header).toLocaleDateString() : "–"}</dd></div>
              <div><dt className={muted}>Attachments</dt><dd className="m-0 font-semibold">{emailMeta.attachments?.length ?? 0}</dd></div>
            </dl>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <PillButton primary disabled={!hasInput || busy} onClick={() => void analyze()}>{busy ? "Analyzing…" : "Analyze Complaint"}</PillButton>
        <PillButton onClick={onManual}>Enter Manually</PillButton>
        {!confirmClear ? (
          <button type="button" onClick={() => setConfirmClear(true)} className={small}>Clear input</button>
        ) : (
          <span className="flex items-center gap-2 text-[0.78rem]">
            Clear what you entered here?
            <button type="button" onClick={clear} className={small}>Yes, clear</button>
            <button type="button" onClick={() => setConfirmClear(false)} className={small}>Keep it</button>
          </span>
        )}
        {intake && <button type="button" onClick={() => setDrawer(true)} className={`${small} ml-auto`}>View Original Source</button>}
      </div>

      {(source === "Image" || source === "Voice") && ocrText && (
        <div className="flex flex-col gap-2">
          <label htmlFor="ocr-text" className="text-[0.8rem] font-bold text-ink">{source === "Voice" ? "Text heard in the recording (check it and correct it if needed)" : "Text read from the image (correct it if needed)"}</label>
          <textarea id="ocr-text" value={ocrText} onChange={(e) => setOcrText(e.target.value)} className={`${textareaClass} !h-[7rem]`} />
          <div>
            <PillButton disabled={!ocrText.trim() || busy} onClick={() => { setBusy(true); void analyzeTextSource(ocrText).finally(() => setBusy(false)); }}>Analyze Extracted Text</PillButton>
          </div>
        </div>
      )}

      {banner && (
        <div role="status" className={`rounded-[0.7rem] border px-4 py-3 text-[0.84rem] ${tone[banner.tone]}`}>
          <p className="m-0 font-semibold">{banner.text}</p>
          {banner.items && banner.items.length > 0 && <p className="m-0 mt-1 text-[0.8rem]">{banner.items.join(" · ")}</p>}
          {banner.tone === "crit" && (
            <p className="m-0 mt-2 flex gap-3">
              <button type="button" className={small} onClick={() => void analyze()}>Try again</button>
              <button type="button" className={small} onClick={onManual}>Enter manually</button>
            </p>
          )}
        </div>
      )}

      <EmailImportDialog open={emailOpen} busy={busy} onClose={() => setEmailOpen(false)} onImport={(s) => void importEmail(s)} />
      {drawer && intake && <OriginalSourceDrawer intake={intake} ocrText={ocrText} onClose={() => setDrawer(false)} />}
    </section>
  );
}

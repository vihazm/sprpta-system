"use client";

import { useEffect, useRef, useState } from "react";
import { ChoiceGroup } from "@/components/dashboard/ChoiceGroup";
import { CharCount, inputClass, textareaClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { PillButton, muted } from "@/components/dashboard/ui";
import {
  loadCapabilities,
  loadReading,
  loadWaitingReadings,
  readAgain,
  readEmail,
  readPhoto,
  readText,
  type Capabilities,
  type ReaderSource,
  type Reading,
  type ReadingSummary,
} from "./api";
import { fillForm } from "./fill";
import type { ComplaintFields } from "./types";

const MAX_TEXT = 20_000;
const SOURCES = ["Text", "Email", "Photo"];
const LANGUAGE: Record<string, string> = { eng: "English", sin: "Sinhala", tam: "Tamil" };

// Fills the form from a message, email or photo the officer was given. What it fills are suggestions.
// It never saves or sends a complaint.
export function ComplaintReader({
  values,
  onFill,
}: {
  values: ComplaintFields;
  onFill: (next: ComplaintFields, readingId: number) => void;
}) {
  const [open, setOpen] = useState(false);
  const [source, setSource] = useState("Text");
  const [text, setText] = useState("");
  const [email, setEmail] = useState<File | null>(null);
  const [fromFile, setFromFile] = useState<ReaderSource>("text"); // where the words in the box came from
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [waiting, setWaiting] = useState<ReadingSummary[]>([]);
  const [result, setResult] = useState<{ reading: Reading; filled: string[]; kept: string[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const latest = useRef(values); // the form as it is when an answer arrives, which may be a while after asking

  useEffect(() => {
    latest.current = values;
  }, [values]);

  useEffect(() => {
    if (!open) return;
    let current = true;
    void Promise.all([loadCapabilities(), loadWaitingReadings()]).then(([able, list]) => {
      if (!current) return;
      if (able.ok) setCapabilities(able.data);
      if (list.ok) setWaiting(list.data);
    });
    return () => {
      current = false;
    };
  }, [open]);

  if (!open) {
    return (
      <PillButton className="self-start !border-dashed" onClick={() => setOpen(true)}>
        <Icon name="attach" />
        Fill from a message, email or photo
      </PillButton>
    );
  }

  async function run(request: () => Promise<{ ok: true; data: Reading } | { ok: false; message: string }>) {
    setBusy(true);
    setError(null);
    const answer = await request();
    setBusy(false);
    if (!answer.ok) return setError(answer.message);
    const { next, filled, kept } = fillForm(latest.current, answer.data, new Date().toLocaleDateString("en-CA"));
    setResult({ reading: answer.data, filled, kept });
    setWaiting((list) => list.filter((item) => item.id !== answer.data.id));
    onFill(next, answer.data.id);
  }

  // A photo only gives text: it goes into the box for the officer to check before it is read.
  async function extract(file: File) {
    setBusy(true);
    setError(null);
    const answer = await readPhoto(file);
    setBusy(false);
    if (!answer.ok) return setError(answer.message);
    if (!answer.data.text) return setError("No words were found. Type the text instead.");
    setText(answer.data.text.slice(0, MAX_TEXT));
    setFromFile("photo");
  }

  const photo = capabilities?.photo_languages ?? [];
  const ready = source === "Email" ? email !== null || text.trim() !== "" : text.trim() !== "";

  return (
    <div className="flex flex-col gap-3 rounded-[1.25rem] border-[1.5px] border-crimson/25 p-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-[0.95rem] font-extrabold">Fill from a message</p>
        <PillButton onClick={() => setOpen(false)}>
          <Icon name="close" size={12} />
          Close
        </PillButton>
      </div>

      <ChoiceGroup
        label="What you have"
        choices={SOURCES.map((value) => ({ value }))}
        defaultValue={source}
        onChange={([value]) => {
          setSource(value);
          setText("");
          setEmail(null);
          setFromFile("text");
          setError(null);
        }}
      />

      {source === "Text" && (
        <p className={muted}>Paste or type the message. English is read best; from Sinhala and Tamil, mostly numbers, dates and amounts are picked out.</p>
      )}

      {source === "Email" && (
        <>
          <p className={muted}>Choose an .eml file, or paste the whole email with its headers. Attachments are listed, not read.</p>
          <input
            type="file"
            accept=".eml,message/rfc822"
            aria-label="Email file"
            className="text-[0.78rem]"
            onChange={(e) => setEmail(e.target.files?.[0] ?? null)}
          />
        </>
      )}

      {source === "Photo" &&
        capabilities &&
        (photo.length === 0 ? (
          <Note tone="neutral">Photo reading is not set up on this server. Type the text instead.</Note>
        ) : (
          <>
            <p className={muted}>JPG or PNG up to 10 MB. Reads {photo.map((code) => LANGUAGE[code]).join(", ")}. Check the words before using them.</p>
            <input
              type="file"
              accept=".jpg,.jpeg,.png"
              aria-label="Photo"
              className="text-[0.78rem]"
              disabled={busy}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void extract(file);
              }}
            />
          </>
        ))}

      {(source === "Text" || source === "Email" || text !== "") && (
        <>
          <textarea
            aria-label={source === "Email" ? "Pasted email" : "Complaint text"}
            className={`${textareaClass} !h-[8rem]`}
            maxLength={source === "Email" ? undefined : MAX_TEXT}
            value={text}
            disabled={source === "Email" && email !== null}
            onChange={(e) => setText(e.target.value)}
          />
          {source !== "Email" && <CharCount value={text} max={MAX_TEXT} />}
        </>
      )}

      <div className="flex flex-wrap items-center gap-2.5">
        <PillButton
          primary
          disabled={busy || !ready}
          onClick={() => void run(() => (source === "Email" ? readEmail(email ?? text) : readText(text, fromFile)))}
        >
          {busy ? "Reading…" : "Read and fill the form"}
        </PillButton>
        {result && (
          <PillButton disabled={busy} onClick={() => void run(() => readAgain(result.reading.id))}>
            Read again
          </PillButton>
        )}
      </div>

      {error && <Note tone="alert">{error}</Note>}

      {result && (
        <div role="status" className="flex flex-col gap-1.5 rounded-[0.9rem] bg-emerald-50 px-3 py-2.5 text-[0.78rem] leading-[1.45] text-emerald-900">
          <p>
            <b>{result.filled.length ? "Filled in: " : "Nothing new was filled in."}</b>
            {result.filled.join(", ")}
          </p>
          {result.kept.length > 0 && <p>Left as you had it: {result.kept.join(", ")}</p>}
          <p>These are suggestions. Check each one before you save.</p>
          {result.reading.attachment_names.length > 0 && (
            <p>Attachments not read: {result.reading.attachment_names.join(", ")}</p>
          )}
          <details>
            <summary className="cursor-pointer font-bold">Original text</summary>
            <p className="mt-1 max-h-[10rem] overflow-y-auto whitespace-pre-wrap">{result.reading.original_text}</p>
          </details>
        </div>
      )}

      {waiting.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <p className="text-[0.78rem] font-bold">Read earlier, not used yet</p>
          {waiting.map((item) => (
            <button
              key={item.id}
              type="button"
              disabled={busy}
              onClick={() => void run(() => loadReading(item.id))}
              className={`${inputClass} !h-auto cursor-pointer py-2 text-left !text-[0.78rem]`}
            >
              {item.preview}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

"use client";

import { useEffect, useRef, useState } from "react";
import { CharCount, inputClass, textareaClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { PillButton, muted } from "@/components/dashboard/ui";
import { ACCEPT, MAX_FILES, checkFile, formatSize, withKnownType } from "@/components/cp/files";
import { FieldError } from "@/components/login/FieldError";
import { notify } from "@/lib/notify";
import { markDone, uploadProof } from "./api";
import { clearDraft, readDraft, saveDraft } from "./draft";
import { formatMoment } from "./query";
import type { IsCase } from "./types";

const NOTE_MAX = 1000;
const QUICK_NOTES = [
  "Written warning issued and recorded.",
  "Fine collected and receipt issued.",
  "Suspension served as decided.",
];

// The browser's own calendar day, as the date box wants it (yyyy-mm-dd).
const today = () => new Date().toLocaleDateString("en-CA");

/**
 * "Mark as done" (UI-IS-03): the day it was carried out, how, and an optional photo or receipt. On a phone it opens
 * from the bottom. Marking a case done cannot be undone from this portal, so the button says so. An unfinished note and
 * its day are kept on the device until it is confirmed.
 */
export function MarkDoneDialog({
  c,
  userId,
  onDone,
  onClose,
}: {
  c: IsCase;
  userId: number;
  onDone: (updated: IsCase, notAttached: string[]) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [kept, setKept] = useState(() => readDraft(userId, c.id)); // what an earlier visit left unfinished
  const [day, setDay] = useState(kept?.day || today());
  const [note, setNote] = useState(kept?.note ?? "");
  const [files, setFiles] = useState<File[]>([]);
  const [problems, setProblems] = useState<string[]>([]);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState("");

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  const noteError = !note.trim() ? "Write a short note about how it was carried out." : "";
  const dayError = !day ? "Choose the day." : day > today() ? "The day cannot be in the future." : "";

  function change(next: { note?: string; day?: string }) {
    const values = { note, day, ...next };
    setNote(values.note);
    setDay(values.day);
    // The day is kept with the note, so a note finished tomorrow still says the work was done today.
    if (values.note.trim() || values.day !== today()) saveDraft(userId, c.id, values.note, values.day);
    else clearDraft(userId, c.id);
  }

  function startAgain() {
    clearDraft(userId, c.id);
    setKept(null);
    setNote("");
    setDay(today());
  }

  function addFiles(list: FileList) {
    const accepted: File[] = [];
    const refused: string[] = [];
    for (const file of Array.from(list)) {
      const problem = checkFile(file);
      if (problem) refused.push(problem);
      else if (files.length + accepted.length >= MAX_FILES) refused.push(`${file.name}: at most ${MAX_FILES} files.`);
      else accepted.push(file);
    }
    setProblems(refused);
    setFiles((f) => [...f, ...accepted]);
  }

  async function confirm() {
    if (busy) return;
    setTried(true);
    if (noteError || dayError) return;
    setBusy(true);
    const done = await markDone(c.id, { note: note.trim(), carriedOutOn: day });
    if (!done.ok) {
      setBusy(false);
      return notify.error("Could not mark it as done", done.message);
    }
    clearDraft(userId, c.id);
    // It is recorded now. A photo that fails does not undo it; the person is told which ones to add again.
    const failed: string[] = [];
    for (const [i, file] of files.entries()) {
      setProgress(`Uploading photo ${i + 1} of ${files.length}…`);
      const sent = await uploadProof(c.id, withKnownType(file));
      if (!sent.ok) failed.push(`${file.name}: ${sent.message}`);
    }
    // the case again, now with its photos
    onDone(done.data, failed);
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="done-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onClose();
      }}
      className="m-auto w-[min(34rem,calc(100vw-1.5rem))] rounded-[1.75rem] bg-white p-6 text-ink shadow-[0_30px_60px_-20px_rgba(60,20,30,0.45)] backdrop:bg-ink/50 max-[599px]:mb-0 max-[599px]:mt-auto max-[599px]:w-full max-[599px]:max-w-none max-[599px]:rounded-b-none max-[599px]:p-5"
    >
      <h2 id="done-title" className="m-0 font-display text-[1.6rem] leading-[1.15]">
        Mark as done
      </h2>
      <p className={`mb-4 mt-1 ${muted}`}>
        {c.reference} · {c.action}
      </p>

      {kept && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2.5 rounded-[1.1rem] bg-emerald-50 px-4 py-3">
          <p className="m-0 flex-[1_1_14rem] text-[0.8rem] font-semibold leading-[1.45] text-emerald-900">
            Your unfinished note from {formatMoment(kept.savedAt)} is back. Choose any photos again.
          </p>
          <PillButton disabled={busy} onClick={startAgain}>
            Start again
          </PillButton>
        </div>
      )}

      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-[0.4rem]">
          <label htmlFor="done-day" className="text-[0.78rem] font-bold">
            Day it was carried out
          </label>
          <input
            id="done-day"
            type="date"
            className={inputClass}
            value={day}
            max={today()}
            onChange={(e) => change({ day: e.target.value })}
            aria-invalid={!!(tried && dayError)}
            aria-describedby="done-day-err"
          />
          <FieldError id="done-day-err" message={tried ? dayError : ""} />
        </div>

        <div className="flex flex-col gap-[0.4rem]">
          <span className="text-[0.78rem] font-bold">Quick notes</span>
          <div className="flex flex-wrap gap-2">
            {QUICK_NOTES.map((text) => (
              <button
                key={text}
                type="button"
                onClick={() => change({ note: text })}
                className="focus-ring min-h-[2.5rem] cursor-pointer rounded-full border-[1.5px] border-[#e4dde0] bg-white px-3.5 text-[0.8rem] font-bold text-slate-ink transition-colors hover:border-crimson hover:text-crimson"
              >
                {text.replace(/\.$/, "")}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-col gap-[0.4rem]">
          <label htmlFor="done-note" className="text-[0.78rem] font-bold">
            How it was carried out <span className="text-crimson">*</span>
          </label>
          <textarea
            id="done-note"
            className={`${textareaClass} !h-[6.5rem]`}
            placeholder="Write a short note"
            maxLength={NOTE_MAX}
            value={note}
            onChange={(e) => change({ note: e.target.value })}
            aria-invalid={!!(tried && noteError)}
            aria-describedby="done-note-err"
          />
          <CharCount value={note} max={NOTE_MAX} />
          <FieldError id="done-note-err" message={tried ? noteError : ""} />
        </div>

        <div className="flex flex-col gap-2">
          <span className="text-[0.78rem] font-bold">Photo or receipt (optional)</span>
          <button
            type="button"
            disabled={busy || files.length >= MAX_FILES}
            onClick={() => input.current?.click()}
            className="focus-ring inline-flex min-h-[3rem] cursor-pointer items-center justify-center gap-2 rounded-[0.95rem] border-[1.5px] border-dashed border-[#d9c9cd] bg-[#faf7f8] px-4 text-[0.86rem] font-bold text-slate-ink transition-colors hover:border-crimson hover:text-crimson disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Icon name="attach" size={16} />
            Take a photo or choose a file
          </button>
          <input
            ref={input}
            type="file"
            multiple
            accept={ACCEPT}
            className="sr-only"
            tabIndex={-1}
            aria-label="Choose photos or receipts"
            onChange={(e) => {
              if (e.target.files?.length) addFiles(e.target.files);
              e.target.value = "";
            }}
          />
          {problems.length > 0 && (
            <ul role="alert" className="m-0 list-none p-0 text-[0.78rem] font-semibold text-error">
              {problems.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          )}
          {files.length > 0 && (
            <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
              {files.map((file, i) => (
                <li key={`${file.name}-${i}`} className="flex items-center gap-2.5 rounded-[0.8rem] bg-[#f7f4f5] px-3 py-2">
                  <span className="min-w-0 flex-1 truncate text-[0.8rem] font-bold">{file.name}</span>
                  <span className="flex-none text-[0.72rem] text-muted">{formatSize(file.size)}</span>
                  <button
                    type="button"
                    disabled={busy}
                    aria-label={`Remove ${file.name}`}
                    onClick={() => setFiles((f) => f.filter((_, n) => n !== i))}
                    className="focus-ring grid size-8 flex-none cursor-pointer place-items-center rounded-full border-0 bg-white text-slate-muted hover:text-crimson"
                  >
                    <Icon name="close" size={13} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <p className={`m-0 ${muted}`}>Once you confirm, this cannot be undone from this portal.</p>

        <div className="flex flex-col-reverse gap-2.5 min-[600px]:flex-row min-[600px]:justify-end">
          <button
            type="button"
            disabled={busy}
            onClick={onClose}
            className="focus-ring h-[3.2rem] cursor-pointer rounded-[0.95rem] border-0 bg-field px-6 text-[0.9rem] font-bold text-slate-ink transition-colors hover:bg-[#e7e8eb] disabled:cursor-wait"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void confirm()}
            className="focus-ring h-[3.2rem] cursor-pointer rounded-[0.95rem] border-0 bg-crimson px-6 text-[0.9rem] font-extrabold text-white transition-colors hover:bg-crimson-hover disabled:cursor-wait disabled:opacity-70"
          >
            {busy ? progress || "Saving…" : "Confirm"}
          </button>
        </div>
      </div>
    </dialog>
  );
}

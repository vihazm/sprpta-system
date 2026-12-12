"use client";

import { useEffect, useRef, useState } from "react";
import { textareaClass } from "@/components/dashboard/controls";
import { PillButton, muted } from "@/components/dashboard/ui";

// A small dialog for bringing an email in: an .eml file or pasted message. The email is read as soon as it is imported.
export function EmailImportDialog({
  open,
  busy,
  onClose,
  onImport,
}: {
  open: boolean;
  busy: boolean;
  onClose: () => void;
  onImport: (source: { file?: File; raw?: string }) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [raw, setRaw] = useState("");

  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);

  const ready = file !== null || raw.trim().length > 0;
  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      aria-labelledby="email-import-title"
      className="m-auto w-[min(34rem,calc(100vw-2rem))] rounded-[1rem] border border-[#E5E7EB] p-0 backdrop:bg-black/30"
    >
      <div className="flex flex-col gap-3 p-5">
        <h2 id="email-import-title" className="m-0 text-[1.05rem] font-extrabold text-ink">Import email</h2>
        <label className="focus-within:ring-2 flex h-11 cursor-pointer items-center justify-center rounded-[0.7rem] border-[1.5px] border-dashed border-[#D1D5DB] bg-field text-[0.84rem] font-bold">
          {file ? file.name : "Upload email file (.eml)"}
          <input type="file" accept=".eml,message/rfc822" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </label>
        <label htmlFor="email-paste" className="text-[0.8rem] font-bold text-ink">Or paste the email content</label>
        <textarea id="email-paste" value={raw} disabled={file !== null} onChange={(e) => setRaw(e.target.value)} placeholder="Paste the whole email, including From, Subject and Date" className={`${textareaClass} !h-[9rem]`} />
        <p className={muted}>The email is kept as received. An email that was imported before is refused.</p>
        <div className="flex justify-end gap-2">
          <PillButton onClick={onClose}>Cancel</PillButton>
          <PillButton primary disabled={!ready || busy} onClick={() => onImport(file ? { file } : { raw })}>Import and Read</PillButton>
        </div>
      </div>
    </dialog>
  );
}

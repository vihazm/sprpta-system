"use client";

import { useRef, useState } from "react";
import { Icon } from "@/components/dashboard/icons";
import { ACCEPT, MAX_FILES, checkFile, withKnownType } from "@/components/cp/files";
import { notify } from "@/lib/notify";
import { uploadProof } from "./api";
import type { IsCase } from "./types";

/**
 * More photos or receipts after "Mark as done", for the person who marked it, until the officer approves.
 * The chosen files are sent at once; the case is then loaded again by the parent.
 */
export function AddProof({ c, onAdded }: { c: IsCase; onAdded: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState("");
  const have = c.done?.proof.length ?? 0;

  async function send(list: FileList) {
    const files = Array.from(list);
    const failed: string[] = [];
    let sent = 0;
    for (const [i, file] of files.entries()) {
      const problem = checkFile(file);
      if (problem) {
        failed.push(problem);
        continue;
      }
      if (have + sent >= MAX_FILES) {
        failed.push(`${file.name}: at most ${MAX_FILES} files.`);
        continue;
      }
      setBusy(`Uploading ${i + 1} of ${files.length}…`);
      const result = await uploadProof(c.id, withKnownType(file));
      if (result.ok) sent += 1;
      else failed.push(`${file.name}: ${result.message}`);
    }
    setBusy("");
    if (sent) notify.success("Added", sent === 1 ? "The file was added to this case." : `${sent} files were added to this case.`);
    if (failed.length) notify.error("Some files were not added", failed.join(" "));
    if (sent) onAdded();
  }

  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        disabled={!!busy || have >= MAX_FILES}
        onClick={() => input.current?.click()}
        className="focus-ring inline-flex min-h-[3rem] cursor-pointer items-center justify-center gap-2 rounded-[0.95rem] border-[1.5px] border-dashed border-[#d9c9cd] bg-[#faf7f8] px-4 text-[0.86rem] font-bold text-slate-ink transition-colors hover:border-crimson hover:text-crimson disabled:cursor-not-allowed disabled:opacity-60"
      >
        <Icon name="attach" size={16} />
        {busy || "Add a photo or receipt"}
      </button>
      <input
        ref={input}
        type="file"
        multiple
        accept={ACCEPT}
        className="sr-only"
        tabIndex={-1}
        aria-label="Choose photos or receipts to add"
        onChange={(e) => {
          if (e.target.files?.length) void send(e.target.files);
          e.target.value = "";
        }}
      />
    </div>
  );
}

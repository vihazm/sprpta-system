"use client";

import { useState } from "react";
import { saveFile } from "@/components/admin/statistics/csv";
import { Icon } from "@/components/dashboard/icons";
import { notify } from "@/lib/notify";
import { loadSolutionDocument } from "./api";
import type { IsCase } from "./types";

/** Saves the solution document Level 2 or 3 made for this case. */
export function DownloadDocument({ c }: { c: IsCase }) {
  const [busy, setBusy] = useState(false);

  async function download() {
    setBusy(true);
    const pdf = await loadSolutionDocument(c.id);
    setBusy(false);
    if (!pdf) return notify.error("Could not download", "The solution document could not be read. Please try again.");
    saveFile(pdf, `Solution document ${c.reference}.pdf`);
  }

  return (
    <button
      type="button"
      disabled={busy}
      onClick={() => void download()}
      className="focus-ring mt-4 inline-flex h-12 cursor-pointer items-center justify-center gap-2 rounded-[0.95rem] border-[1.5px] border-crimson bg-white px-5 text-[0.86rem] font-extrabold text-crimson transition-colors hover:bg-crimson hover:text-white disabled:cursor-wait disabled:opacity-70 max-[599px]:w-full"
    >
      <Icon name="download" size={16} />
      {busy ? "Downloading…" : "Download solution document"}
    </button>
  );
}

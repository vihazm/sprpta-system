"use client";

import { useState } from "react";
import { saveFile } from "@/components/admin/statistics/csv";
import { inputClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { Card, CardHeading } from "@/components/dashboard/ui";
import { notify } from "@/lib/notify";
import { loadWorkSummary } from "./api";
import type { HandledPage } from "./types";

const monthName = (month: string) =>
  new Date(`${month}-01T00:00:00Z`).toLocaleDateString("en-GB", { timeZone: "UTC", month: "long", year: "numeric" });

/** One month of the person's work as a PDF to hand to a supervisor. Only months with work in them can be chosen. */
export function WorkSummary({ months, className = "" }: { months: HandledPage["months"]; className?: string }) {
  const [month, setMonth] = useState(months[0]?.month ?? "");
  const [busy, setBusy] = useState(false);

  async function download() {
    setBusy(true);
    const pdf = await loadWorkSummary(month);
    setBusy(false);
    if (!pdf) return notify.error("Could not download", "The summary could not be made. Please try again.");
    saveFile(pdf, `Work summary ${monthName(month)}.pdf`);
  }

  return (
    <Card className={`!flex-row flex-wrap items-center justify-between ${className}`}>
      <CardHeading title="Monthly work summary" subtitle="Your cases of one month as a PDF, with room to sign." />
      <div className="flex flex-wrap items-center gap-2.5 max-[599px]:w-full">
        <label className="max-[599px]:w-full">
          <span className="sr-only">Month</span>
          <select className={inputClass} value={month} onChange={(e) => setMonth(e.target.value)}>
            {months.map((m) => (
              <option key={m.month} value={m.month}>
                {monthName(m.month)} ({m.cases} {m.cases === 1 ? "case" : "cases"})
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          disabled={busy}
          onClick={() => void download()}
          className="focus-ring inline-flex h-11 cursor-pointer items-center justify-center gap-2 rounded-[0.9rem] border-0 bg-crimson px-5 text-[0.86rem] font-extrabold text-white transition-colors hover:bg-crimson-hover disabled:cursor-wait disabled:opacity-70 max-[599px]:w-full"
        >
          <Icon name="download" size={16} />
          {busy ? "Making the PDF…" : "Download PDF"}
        </button>
      </div>
    </Card>
  );
}

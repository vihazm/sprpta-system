"use client";

import { useState } from "react";
import { Field, inputClass, textareaClass } from "@/components/dashboard/controls";
import { muted } from "@/components/dashboard/ui";
import type { ComplaintFields } from "./types";

// What the complainant reported beyond the main fields. All of it is optional, in the complainant's words and
// not checked against any record: names written here never create or change a person, and nothing here is verified.
const FIELDS: { key: keyof ComplaintFields; label: string; placeholder?: string }[] = [
  { key: "reportedDriver", label: "Driver name (reported)" },
  { key: "reportedConductor", label: "Conductor name (reported)" },
  { key: "reportedOwner", label: "Vehicle owner name (reported)" },
  { key: "reportedRouteNumber", label: "Route number (reported)", placeholder: "For example 375/2" },
  { key: "reportedRouteName", label: "Route name (reported)", placeholder: "For example Akuressa - Galle" },
  { key: "reportedOrigin", label: "Starting location" },
  { key: "reportedDestination", label: "Destination" },
  { key: "reportedFare", label: "Reported fare (LKR)" },
  { key: "ticketNumber", label: "Ticket number" },
];

const EXTRA: (keyof ComplaintFields)[] = [...FIELDS.map((f) => f.key), "specialNotes"];

export function AdditionalDetails({
  values,
  set,
}: {
  values: ComplaintFields;
  set: <K extends keyof ComplaintFields>(key: K, value: ComplaintFields[K]) => void;
}) {
  // Opens by itself when something was read from the complaint or saved earlier; the officer can still fold it.
  const filled = EXTRA.some((key) => String(values[key] ?? "").trim() !== "");
  const [chosen, setChosen] = useState<boolean | null>(null);
  const open = chosen ?? filled;
  return (
    <section aria-label="Additional details" className="rounded-[1.1rem] border border-black/10">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setChosen(!open)}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left text-[0.9rem] font-extrabold"
      >
        <span>
          Additional details <span className="font-semibold text-muted">(optional){filled && !open ? " · filled" : ""}</span>
        </span>
        <span aria-hidden="true">{open ? "−" : "+"}</span>
      </button>
      {open && (
        <div className="flex flex-col gap-3.5 border-t border-black/10 px-4 py-4">
          <p className={muted}>
            Reported information: it is what the complainant said, not verified, and it does not change any official record.
          </p>
          <div className="grid gap-3.5 sm:grid-cols-3">
            {FIELDS.map(({ key, label, placeholder }) => (
              <Field key={key} label={label} htmlFor={`ad-${key}`}>
                <input
                  id={`ad-${key}`}
                  className={inputClass}
                  value={String(values[key] ?? "")}
                  placeholder={placeholder}
                  inputMode={key === "reportedFare" ? "decimal" : undefined}
                  onChange={(e) => set(key, e.target.value as never)}
                />
              </Field>
            ))}
          </div>
          <Field label="Special notes" htmlFor="ad-notes">
            <textarea
              id="ad-notes"
              className={textareaClass}
              maxLength={2000}
              value={values.specialNotes}
              placeholder="Enter any additional information related to this complaint..."
              onChange={(e) => set("specialNotes", e.target.value)}
            />
          </Field>
        </div>
      )}
    </section>
  );
}

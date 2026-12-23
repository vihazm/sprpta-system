"use client";

import { useState } from "react";
import { Field, inputClass, textareaClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { PillButton, muted } from "@/components/dashboard/ui";
import type { ReportedDetails } from "./types";

export const NOTHING_REPORTED: ReportedDetails = {
  driverName: "",
  conductorName: "",
  ownerName: "",
  routeNumber: "",
  routeName: "",
  origin: "",
  destination: "",
  fare: "",
  ticketNumber: "",
  notes: "",
};

const FIELDS: { key: keyof ReportedDetails; label: string; max: number }[] = [
  { key: "driverName", label: "Driver name", max: 120 },
  { key: "conductorName", label: "Conductor name", max: 120 },
  { key: "ownerName", label: "Owner name", max: 120 },
  { key: "routeNumber", label: "Route number", max: 20 },
  { key: "routeName", label: "Route name", max: 120 },
  { key: "origin", label: "Start", max: 120 },
  { key: "destination", label: "Destination", max: 120 },
  { key: "fare", label: "Fare (Rs.)", max: 10 },
  { key: "ticketNumber", label: "Ticket number", max: 40 },
];

const filled = (value: ReportedDetails) => Object.values(value).some((text) => text !== "");

// Optional details the form has no other field for. Closed until the officer needs it.
export function ReportedDetailsFields({
  value,
  onChange,
}: {
  value: ReportedDetails;
  onChange: (value: ReportedDetails) => void;
}) {
  const [opened, setOpened] = useState(false);
  const open = opened || filled(value);

  if (!open) {
    return (
      <PillButton className="self-start !border-dashed" onClick={() => setOpened(true)}>
        <Icon name="plus" />
        Add details the complainant reported
      </PillButton>
    );
  }

  return (
    <div className="flex flex-col gap-3.5 rounded-[1.25rem] border-[1.5px] border-dashed border-[#e8c9cf] p-4">
      <div>
        <p className="text-[0.81rem] font-extrabold">Reported by the complainant, not verified</p>
        <p className={muted}>Kept as written. They do not change any record or affect forwarding.</p>
      </div>
      <div className="grid gap-3.5 sm:grid-cols-3">
        {FIELDS.map((field) => (
          <Field key={field.key} label={field.label} htmlFor={`r-${field.key}`}>
            <input
              id={`r-${field.key}`}
              className={inputClass}
              type={field.key === "fare" ? "number" : "text"}
              min={field.key === "fare" ? 0 : undefined}
              step={field.key === "fare" ? "0.01" : undefined}
              maxLength={field.max}
              value={value[field.key]}
              onChange={(e) => onChange({ ...value, [field.key]: e.target.value })}
            />
          </Field>
        ))}
      </div>
      <Field label="Special notes" htmlFor="r-notes">
        <textarea
          id="r-notes"
          className={textareaClass}
          maxLength={1000}
          value={value.notes}
          onChange={(e) => onChange({ ...value, notes: e.target.value })}
        />
      </Field>
    </div>
  );
}

// The same details, read-only, for a complaint that can no longer be changed.
export function ReportedSummary({ value }: { value: ReportedDetails }) {
  if (!filled(value)) return null;
  const rows = [...FIELDS, { key: "notes" as const, label: "Special notes" }].filter((f) => value[f.key] !== "");

  return (
    <div className="rounded-[1.1rem] bg-[#faf6f7] px-4 py-3 text-[0.81rem]">
      <p className="font-extrabold">Reported by the complainant, not verified</p>
      <div className="mt-1 flex flex-wrap gap-x-6 gap-y-1">
        {rows.map((field) => (
          <span key={field.key}>
            {field.label} <b>{value[field.key]}</b>
          </span>
        ))}
      </div>
    </div>
  );
}

"use client";

import { useState } from "react";
import { Field, inputClass } from "@/components/dashboard/controls";
import { Card, CardHeading, Chip, PillButton, muted } from "@/components/dashboard/ui";
import { lookupVehicle } from "@/components/l1/entry/api";
import type { VehicleRecord } from "@/components/l1/entry/types";

type Result = { kind: "found"; vehicle: VehicleRecord } | { kind: "missing" } | { kind: "error"; message: string } | null;

// Looks a bus up by its registration number in the vehicle records, read-only. What it shows is the vehicle's own
// registration (permit, owner, area). It says nothing about which trip ran on a given day or who was on duty.
export function VehicleLookup() {
  const [number, setNumber] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result>(null);

  async function search() {
    const value = number.trim();
    if (!value || busy) return;
    setBusy(true);
    const found = await lookupVehicle(value);
    setBusy(false);
    if (found.ok) setResult({ kind: "found", vehicle: found.data });
    else if (found.status === 404) setResult({ kind: "missing" });
    else setResult({ kind: "error", message: found.message });
  }

  return (
    <Card>
      <CardHeading
        title="Bus & permit lookup"
        subtitle="Check a bus registration number against the vehicle records. This is reference information only; a complaint does not need it."
      />
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void search();
        }}
      >
        <Field label="Bus registration number" htmlFor="v-number">
          <input
            id="v-number"
            className={inputClass}
            value={number}
            placeholder="For example ND-7782"
            onChange={(e) => {
              setNumber(e.target.value);
              setResult(null);
            }}
          />
        </Field>
        <PillButton primary disabled={busy || !number.trim()} onClick={() => void search()}>
          {busy ? "Searching…" : "Search"}
        </PillButton>
      </form>

      {result?.kind === "found" && (
        <div className="mt-4 flex flex-col gap-3 rounded-[1.1rem] bg-emerald-50 px-4 py-3.5 text-[0.85rem] text-emerald-900" role="status">
          <div className="flex items-center gap-2">
            <b className="text-[0.95rem]">{result.vehicle.number}</b>
            <Chip tone="ok">On record</Chip>
          </div>
          <dl className="grid gap-x-6 gap-y-1.5 sm:grid-cols-2">
            <Row label="Type" value={result.vehicle.type === "bus" ? "Bus" : "Trishaw"} />
            <Row label="Permit number" value={result.vehicle.permit ?? "No valid permit on record"} />
            <Row label="Registered owner" value={result.vehicle.owner ?? "Not on record"} />
            <Row label="Registered area" value={result.vehicle.area} />
            <Row label="Earlier complaints" value={String(result.vehicle.pastComplaints)} />
          </dl>
          <p className="text-[0.75rem]">
            This is the vehicle&apos;s registration. It does not show which route or trip it ran on any particular day.
          </p>
        </div>
      )}
      {result?.kind === "missing" && (
        <p className="mt-4 rounded-[1.1rem] bg-amber-50 px-4 py-3 text-[0.85rem] text-amber-900" role="status">
          No vehicle on record has that number. It is unverified. A complaint can still be registered with the number as
          reported; the officer then chooses the responsible area.
        </p>
      )}
      {result?.kind === "error" && (
        <p className={`mt-4 ${muted}`} role="alert">
          {result.message}
        </p>
      )}
    </Card>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex gap-2">
      <dt className="font-semibold opacity-70">{label}</dt>
      <dd className="font-bold">{value}</dd>
    </div>
  );
}

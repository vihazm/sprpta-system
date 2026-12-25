"use client";

import { useEffect, useRef, useState } from "react";
import { ConfirmDialog } from "@/components/dashboard/ConfirmDialog";
import { Field, inputClass } from "@/components/dashboard/controls";
import { Card, Chip, PillButton, muted, type ChipTone } from "@/components/dashboard/ui";
import { notify } from "@/lib/notify";
import { loadTrips, moveTrip, type RecordStatus, type Trip, type TripList } from "./api";

const th = "px-2.5 py-1 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";

const TABS: { value: RecordStatus | null; label: string }[] = [
  { value: "draft", label: "Waiting for approval" },
  { value: "approved", label: "Approved" },
  { value: "published", label: "Published" },
  { value: null, label: "All" },
];
const CHIP: Record<RecordStatus, { label: string; tone: ChipTone }> = {
  draft: { label: "Waiting", tone: "warn" },
  approved: { label: "Approved", tone: "info" },
  published: { label: "Published", tone: "ok" },
};

// Daily bus records. One moves from waiting to approved to published, and Level 1 lookups see only published ones.
export function DailyRecords({ initial }: { initial?: TripList }) {
  const [status, setStatus] = useState<RecordStatus | null>("draft");
  const [date, setDate] = useState("");
  const [data, setData] = useState<TripList | null>(initial ?? null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0); // reads the list again after a change
  const [publishing, setPublishing] = useState<Trip | null>(null);
  const [busy, setBusy] = useState(false);

  const firstShown = useRef(initial !== undefined);
  useEffect(() => {
    if (firstShown.current) {
      firstShown.current = false; // the page came with the list already
      return;
    }
    let current = true;
    void loadTrips(status, date).then((result) => {
      if (!current) return;
      setError(result.ok ? null : result.message);
      if (result.ok) setData(result.data);
    });
    return () => {
      current = false;
    };
  }, [status, date, version]);

  async function move(trip: Trip, step: "approve" | "publish") {
    setBusy(true);
    const result = await moveTrip(trip.id, step);
    setBusy(false);
    setPublishing(null);
    setVersion((v) => v + 1);
    if (!result.ok) return notify.error(`Could not ${step} the record`, result.message);
    notify.success(step === "approve" ? "Record approved" : "Record published", `${trip.vehicle_number}, ${trip.service_date}.`);
  }

  const rows = data?.items ?? [];

  return (
    <Card className="gap-[0.9rem]">
      <div>
        <h2 className="text-[1.25rem] font-extrabold tracking-[-0.015em]">Daily bus records</h2>
        <p className={`mt-0.5 ${muted}`}>
          Check what was recorded, approve it, then publish it. Level 1 lookups show published records only.
        </p>
      </div>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-wrap gap-1 rounded-full bg-field p-1">
          {TABS.map((tab) => (
            <button
              key={tab.label}
              type="button"
              aria-pressed={status === tab.value}
              onClick={() => setStatus(tab.value)}
              className={`focus-ring cursor-pointer rounded-full px-3.5 py-2 text-[0.78rem] font-bold transition-colors ${
                status === tab.value ? "bg-ink text-white" : "text-muted hover:text-ink"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <Field label="Service date" htmlFor="records-date">
          <input id="records-date" type="date" className={inputClass} value={date} onChange={(e) => setDate(e.target.value)} />
        </Field>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-y-1 text-[0.81rem]">
          <thead>
            <tr>
              <th className={th}>Date and time</th>
              <th className={th}>Bus</th>
              <th className={th}>Trip</th>
              <th className={th}>On duty</th>
              <th className={th}>Status</th>
              <th className={th}>
                <span className="sr-only">Action</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((trip) => (
              <tr key={trip.id} className="*:bg-[#faf6f7] *:px-2.5 *:py-2.5 *:first:rounded-l-[1.1rem] *:last:rounded-r-[1.1rem]">
                <td className="whitespace-nowrap tabular-nums">
                  {trip.service_date}, {trip.departure_time.slice(0, 5)}
                </td>
                <td>
                  <b className="whitespace-nowrap font-extrabold">{trip.vehicle_number}</b>
                  <span className={`block ${muted}`}>{trip.permit_number}</span>
                </td>
                <td>
                  {trip.origin} to {trip.destination}
                  <span className={`block ${muted}`}>{trip.route}</span>
                </td>
                <td>
                  {trip.driver ?? "No driver"}
                  <span className={`block ${muted}`}>{trip.conductor ?? "No conductor"}</span>
                </td>
                <td>
                  <Chip tone={CHIP[trip.status].tone}>{CHIP[trip.status].label}</Chip>
                </td>
                <td className="text-right">
                  {trip.status === "draft" && (
                    <PillButton primary disabled={busy} onClick={() => void move(trip, "approve")}>
                      Approve
                    </PillButton>
                  )}
                  {trip.status === "approved" && (
                    <PillButton primary disabled={busy} onClick={() => setPublishing(trip)}>
                      Publish
                    </PillButton>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {(error || !data || rows.length === 0) && (
          <p className="py-8 text-center text-[0.86rem] text-muted">
            {error ?? (data ? "No records here." : "Loading…")}
          </p>
        )}
      </div>
      {data && data.total > rows.length && (
        <p className={muted}>
          Showing the newest {rows.length} of {data.total}. Choose a date to narrow the list.
        </p>
      )}

      {publishing && (
        <ConfirmDialog
          title="Publish this record?"
          confirmLabel="Publish"
          busy={busy}
          onConfirm={() => void move(publishing, "publish")}
          onCancel={() => setPublishing(null)}
        >
          Level 1 officers will see {publishing.vehicle_number} on {publishing.service_date} in their lookups. It cannot
          be taken back from here.
        </ConfirmDialog>
      )}
    </Card>
  );
}

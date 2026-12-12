"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Card, Chip, PillLink, muted } from "@/components/dashboard/ui";
import { SelectedBusDetails } from "@/components/l1/entry/SelectedBusDetails";
import { ComplaintPerformanceImpact } from "@/components/l1/performance/ComplaintPerformanceImpact";
import type { FormOptions, SavedComplaint } from "@/components/l1/entry/types";
import { STATUS_TONE, statusLabel } from "@/components/l1/status";
import { api } from "@/lib/api-client";

const TABS = ["Overview", "Evidence", "Vehicle", "History"] as const;
type Tab = (typeof TABS)[number];

function Item({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <div className="min-w-0">
      <dt className={muted}>{label}</dt>
      <dd className="m-0 break-words text-[0.88rem] font-semibold text-ink">{value || <span className="font-normal text-muted">Not recorded</span>}</dd>
    </div>
  );
}

type HistoryEvent = {
  id: number;
  action: string;
  occurred_at: string;
  actor: string | null;
  from_status: string | null;
  to_status: string | null;
  reason: string | null;
};

const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="m-0 mb-2 text-[0.8rem] font-extrabold uppercase tracking-[0.07em] text-muted">{title}</h3>
      <dl className="m-0 grid gap-x-8 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">{children}</dl>
    </section>
  );
}

const size = (bytes: number) => (bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`);

// A complaint as Level 1 may see it. Forwarded and rejected complaints are read-only; a draft or an incomplete one
// can be continued. Only what the server returns is shown: Level 2 reasoning is never part of it.
export function ComplaintDetails({ complaint, options }: { complaint: SavedComplaint; options?: FormOptions }) {
  const [tab, setTab] = useState<Tab>("Overview");
  // The complaint's own audit events, read when the History tab is first opened.
  const [history, setHistory] = useState<HistoryEvent[] | "error" | null>(null);
  useEffect(() => {
    if (tab !== "History" || history !== null) return;
    let current = true;
    (async () => {
      const result = await api<{ items: HistoryEvent[] }>(`/api/l1/complaints/${complaint.id}/history`);
      if (current) setHistory(result.ok ? result.data.items : "error");
    })();
    return () => {
      current = false;
    };
  }, [tab, history, complaint.id]);
  const v = complaint.values;
  const label = statusLabel(complaint.status);
  const editable = complaint.status === "draft" || complaint.status === "incomplete";
  const name = (list: { id: number; name: string }[] | undefined, id: number | null) => list?.find((o) => o.id === id)?.name ?? null;
  const route = options?.routes.find((r) => r.id === v.routeId)?.name ?? complaint.duty?.route ?? null;

  const reported: [string, string][] = [
    ["Driver", v.reportedDriver],
    ["Conductor", v.reportedConductor],
    ["Vehicle owner", v.reportedOwner],
    ["Route number", v.reportedRouteNumber],
    ["Route name", v.reportedRouteName],
    ["Starting location", v.reportedOrigin],
    ["Destination", v.reportedDestination],
    ["Reported fare (LKR)", v.reportedFare],
    ["Ticket number", v.ticketNumber],
  ];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <Link href="/l1/complaints" className="focus-ring text-[0.8rem] font-bold text-crimson-hover hover:underline">← Back to My Complaints</Link>
          <h1 className="m-0 mt-1 break-words text-[1.4rem] font-extrabold tracking-[-0.02em] text-ink">{v.subject || "No subject"}</h1>
          <p className="m-0 mt-1 flex flex-wrap items-center gap-2 text-[0.84rem] text-muted">
            <b className="text-ink">{complaint.reference ?? "Draft (no reference yet)"}</b>
            <Chip tone={STATUS_TONE[label] ?? "info"}>{label}</Chip>
            {!editable && <span>Read-only</span>}
          </p>
        </div>
        {editable && <PillLink primary href={`/l1/new-complaint?id=${complaint.id}`}>Continue Editing</PillLink>}
      </div>

      <div role="tablist" aria-label="Complaint sections" className="flex flex-wrap gap-1 border-b border-[#E5E7EB]">
        {TABS.map((t) => (
          <button
            key={t}
            role="tab"
            type="button"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
            className={`focus-ring -mb-px cursor-pointer border-b-2 px-4 py-2 text-[0.84rem] font-bold ${tab === t ? "border-crimson text-crimson" : "border-transparent text-muted hover:text-ink"}`}
          >
            {t}
          </button>
        ))}
      </div>

      <Card>
        {tab === "Overview" && (
          <div className="flex flex-col gap-5">
            <Group title="Complaint">
              <Item label="Category" value={complaint.categoryName} />
              <Item label="Against" value={complaint.targetName} />
              <Item label="Severity" value={name(options?.severities, v.severityId)} />
              <Item label="Received through" value={name(options?.mediums, v.mediumId)} />
              <Item label="Responsible area" value={complaint.area} />
              <Item label="Assigned Level 2 officer" value={complaint.officer} />
            </Group>
            <div>
              <p className={muted}>Description</p>
              <p className="m-0 whitespace-pre-line break-words text-[0.88rem] text-ink">{v.description || "Not recorded"}</p>
            </div>
            <Group title="Incident">
              <Item label="Incident date" value={v.date} />
              <Item label="Incident time" value={v.incidentTime} />
              <Item label="Location" value={v.incidentLocation} />
              <Item label="Bus number" value={v.vehicleNumber} />
              <Item label="Route" value={route} />
              <Item label="Person complained about" value={v.personName} />
            </Group>
            <Group title="Complainant">
              <Item label="Name" value={v.anonymous ? "Anonymous" : v.name} />
              <Item label="Mobile" value={v.anonymous ? null : v.mobile} />
              <Item label="Email" value={v.anonymous ? null : v.email} />
            </Group>
            {reported.some(([, value]) => value) && (
              <Group title="Additional details (reported, not verified)">
                {reported
                  .filter(([, value]) => value)
                  .map(([label, value]) => (
                    <Item key={label} label={label} value={value} />
                  ))}
              </Group>
            )}
            {v.specialNotes && (
              <div>
                <p className={muted}>Special notes</p>
                <p className="m-0 whitespace-pre-line break-words text-[0.88rem] text-ink">{v.specialNotes}</p>
              </div>
            )}
            <ComplaintPerformanceImpact complaintId={complaint.id} />
          </div>
        )}

        {tab === "Evidence" && (
          <div className="flex flex-col gap-3">
            {complaint.attachments.length === 0 ? (
              <p className={muted}>No files are attached to this complaint.</p>
            ) : (
              <ul className="m-0 flex list-none flex-col p-0">
                {complaint.attachments.map((a) => (
                  <li key={a.id} className="flex items-center justify-between gap-3 border-t border-[#EEF0F3] py-2 first:border-t-0">
                    <span className="min-w-0 truncate text-[0.86rem] font-semibold">{a.name}</span>
                    <span className={muted}>{size(a.size)}</span>
                  </li>
                ))}
              </ul>
            )}
            <p className={muted}>Opening or downloading an attached file is not available yet: the server has no read endpoint for evidence files.</p>
          </div>
        )}

        {tab === "Vehicle" && (
          <div className="flex flex-col gap-3">
            <Group title="Bus">
              <Item label="Bus number (as reported)" value={v.vehicleNumber} />
              <Item label="Incident date" value={v.date} />
              <Item label="Status" value={complaint.vehicle ? "On record" : v.vehicleNumber ? "Not on record: unverified" : null} />
            </Group>
            {complaint.vehicle && (
              <Group title="Vehicle record (registration, not that day's trip)">
                <Item label="Permit" value={complaint.vehicle.permit} />
                <Item label="Registered owner" value={complaint.vehicle.owner} />
                <Item label="Registered area" value={complaint.vehicle.area} />
              </Group>
            )}
            {complaint.duty && (
              <SelectedBusDetails record={complaint.duty} heading="Historical duty record saved with this complaint" />
            )}
          </div>
        )}

        {tab === "History" && (
          <div className="flex flex-col gap-2">
            <p className="m-0 text-[0.88rem] font-semibold">Current status: {label}</p>
            {history === null && <p className={muted}>Loading history…</p>}
            {history === "error" && <p className={muted}>The history could not be loaded.</p>}
            {Array.isArray(history) && history.length === 0 && <p className={muted}>No events recorded yet.</p>}
            {Array.isArray(history) && history.length > 0 && (
              <ol className="m-0 flex list-none flex-col p-0">
                {history.map((e) => (
                  <li key={e.id} className="border-t border-[#EEF0F3] py-2 text-[0.86rem] first:border-t-0">
                    <b>{e.action.replaceAll(".", " · ").replaceAll("_", " ")}</b>
                    {e.from_status && e.to_status ? ` (${e.from_status} → ${e.to_status})` : ""}
                    <span className={muted}> · {when(e.occurred_at)} · {e.actor ?? "System"}</span>
                    {e.reason && <span className="block text-muted">{e.reason}</span>}
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}

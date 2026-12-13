"use client";

import { useEffect, useState } from "react";
import { muted } from "@/components/dashboard/ui";
import { api } from "@/lib/api-client";

type Stage = { key: string; label: string; at: string | null; state: "done" | "current" | "waiting" | "skipped"; note: string | null };
type Event = { id: number; at: string; text: string; actor: string | null; reason: string | null };
type Timeline = { status: string; reference: string | null; paused: boolean; stages: Stage[]; events: Event[] };

const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
const DOT: Record<Stage["state"], string> = {
  done: "bg-green-600 border-green-600",
  current: "bg-amber-400 border-amber-500 animate-pulse",
  waiting: "bg-white border-slate-300",
  skipped: "bg-white border-slate-200",
};

// The stages this complaint has really reached, each with the time that was recorded, then the recorded events. A stage that
// has not happened has no time; nothing is estimated.
export function ComplaintTimeline({ complaintId, statusLabel }: { complaintId: number; statusLabel: string }) {
  const [data, setData] = useState<Timeline | "error" | null>(null);
  useEffect(() => {
    let current = true;
    (async () => {
      const result = await api<Timeline>(`/api/l1/complaints/${complaintId}/timeline`);
      if (current) setData(result.ok ? result.data : "error");
    })();
    return () => {
      current = false;
    };
  }, [complaintId]);

  return (
    <div className="flex flex-col gap-3">
      <p className="m-0 text-[0.88rem] font-semibold">Current status: {statusLabel}</p>
      {data === null && <p className={muted}>Loading the timeline…</p>}
      {data === "error" && <p className={muted}>The timeline could not be loaded.</p>}
      {data && data !== "error" && (
        <>
          {data.paused && <p className="m-0 rounded-xl bg-amber-50 px-3 py-2 text-[0.8rem] text-amber-900">Waiting for missing details: the time clock is paused.</p>}
          <ol aria-label="Complaint progress" className="m-0 flex list-none flex-col gap-0 p-0">
            {data.stages.map((s) => (
              <li key={s.key} className={`flex gap-3 pb-3 ${s.state === "skipped" ? "opacity-60" : ""}`}>
                <span aria-hidden="true" className={`mt-1 size-3.5 shrink-0 rounded-full border-2 ${DOT[s.state]}`} />
                <span className="text-[0.86rem]">
                  <b>{s.label}</b>
                  <span className={muted}>
                    {" · "}
                    {s.at ? when(s.at) : s.state === "current" ? "in progress" : s.state === "skipped" ? "not needed so far" : "not yet"}
                  </span>
                  {s.note && <span className="block text-[0.78rem] text-muted">{s.note}</span>}
                </span>
              </li>
            ))}
          </ol>
          <h3 className="m-0 text-[0.8rem] font-extrabold uppercase tracking-[0.07em] text-muted">Recorded events</h3>
          {data.events.length === 0 ? (
            <p className={muted}>No events recorded yet.</p>
          ) : (
            <ol className="m-0 flex list-none flex-col p-0">
              {data.events.map((e) => (
                <li key={e.id} className="border-t border-[#EEF0F3] py-2 text-[0.84rem] first:border-t-0">
                  <b>{e.text}</b>
                  <span className={muted}> · {when(e.at)} · {e.actor ?? "System"}</span>
                  {e.reason && <span className="block text-muted">{e.reason}</span>}
                </li>
              ))}
            </ol>
          )}
        </>
      )}
    </div>
  );
}

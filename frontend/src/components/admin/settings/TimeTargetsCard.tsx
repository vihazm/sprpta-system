"use client";

import { useState } from "react";
import { Note } from "@/components/dashboard/Note";
import { SEVERITY_COLOR, type Severity } from "@/components/dashboard/severity";
import { Card, CardHeading, PillButton } from "@/components/dashboard/ui";
import { notify } from "@/lib/notify";
import { saveTimeTargets, type TimeTarget } from "./api";
import { NumberInput, parsed } from "./NumberInput";

const th = "px-2 py-1 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";
const FIELDS = [
  { key: "forward_days", label: "Forward by" },
  { key: "decide_days", label: "Decide by" },
  { key: "close_days", label: "Close by" },
] as const;

type Field = (typeof FIELDS)[number]["key"];
type Row = Record<Field, string>;

const asRows = (targets: TimeTarget[]): Row[] =>
  targets.map((t) => ({ forward_days: String(t.forward_days), decide_days: String(t.decide_days), close_days: String(t.close_days) }));

// The forward-by, decide-by and close-by days of each severity (UI-AD-12). They are read by the Overdue flag, the
// Level 1 form, the dashboards and the statistics, so a saved change shows everywhere at once.
export function TimeTargetsCard({ initial }: { initial: TimeTarget[] }) {
  const [saved, setSaved] = useState(initial);
  const [rows, setRows] = useState(() => asRows(initial));
  const [busy, setBusy] = useState(false);

  const changed = JSON.stringify(rows) !== JSON.stringify(asRows(saved));
  const set = (i: number, field: Field, value: string) =>
    setRows((current) => current.map((row, j) => (j === i ? { ...row, [field]: value } : row)));

  async function save() {
    const targets = saved.map((t, i) => ({
      ...t,
      forward_days: parsed(rows[i].forward_days),
      decide_days: parsed(rows[i].decide_days),
      close_days: parsed(rows[i].close_days),
    }));
    const empty = targets.find((t) => FIELDS.some((f) => t[f.key] === null || !Number.isInteger(t[f.key])));
    if (empty) return notify.error("Check the time targets", `${empty.name}: enter whole days in every box.`);

    setBusy(true);
    const result = await saveTimeTargets(targets as TimeTarget[]);
    setBusy(false);
    if (!result.ok) return notify.error("Could not save the time targets", result.message);
    setSaved(result.data.time_targets);
    setRows(asRows(result.data.time_targets));
    notify.success("Time targets saved", "The new days apply straight away.");
  }

  return (
    <Card>
      <CardHeading title="Time targets" subtitle="Calendar days from registration, for each severity" />
      <div className="relative overflow-x-auto">
        <table className="w-full border-separate border-spacing-y-1 text-[0.81rem]">
          <thead>
            <tr>
              <th className={th}>Severity</th>
              {FIELDS.map((f) => (
                <th key={f.key} className={th}>
                  {f.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {saved.map((t, i) => (
              <tr key={t.severity_id} className="*:px-2 *:py-1.5">
                <td className="whitespace-nowrap font-extrabold">
                  <span
                    aria-hidden="true"
                    className="mr-2 inline-block size-2.5 rounded-full"
                    style={{ background: SEVERITY_COLOR[t.name.toLowerCase() as Severity] ?? "#94a3b8" }}
                  />
                  {t.name}
                </td>
                {FIELDS.map((f) => (
                  <td key={f.key}>
                    <NumberInput
                      id={`target-${t.severity_id}-${f.key}`}
                      label={`${t.name}, ${f.label.toLowerCase()} (days)`}
                      value={rows[i][f.key]}
                      max={365}
                      onChange={(value) => set(i, f.key, value)}
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Note>
        0 means the same day. The days must not get shorter from forward by to close by. A change applies straight away,
        also to cases that are already open, and is recorded in the audit trail.
      </Note>
      <PillButton primary className="self-start" disabled={busy || !changed} onClick={save}>
        {busy ? "Saving…" : "Save time targets"}
      </PillButton>
    </Card>
  );
}

"use client";

import { useState } from "react";
import { ChoiceGroup } from "@/components/dashboard/ChoiceGroup";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, Chip, PillButton, PillLink, muted } from "@/components/dashboard/ui";
import {
  RECOMMENDATION_STATUS_LABEL,
  RECOMMENDATION_TONE,
  RECOMMENDATION_TYPE_LABEL,
  dateTime,
  historyText,
  shortDate,
} from "@/components/l2/format";
import type { RecommendationStatus } from "@/components/l2/types";
import { notify } from "@/lib/notify";
import type { ManagedRecommendation } from "../types";
import { changeStatus } from "./api";

const STATUSES = Object.keys(RECOMMENDATION_STATUS_LABEL) as RecommendationStatus[];

// One recommendation and its status (UI-L3-06). Only Level 3 changes the status. Commendation verified is offered
// for commendations only: it makes the commendation count for the named person's rating.
export function RecommendationManager({ initial }: { initial: ManagedRecommendation }) {
  const [r, setR] = useState(initial);
  const [status, setStatus] = useState(initial.status);
  const [busy, setBusy] = useState(false);

  const offered = STATUSES.filter((s) => s !== "commendation_verified" || r.type === "commendation");
  const choices = offered.map((s) => ({ value: RECOMMENDATION_STATUS_LABEL[s] }));

  async function save() {
    setBusy(true);
    const result = await changeStatus(r.id, status);
    setBusy(false);
    if (!result.ok) return notify.error("Could not change the status", result.message);
    setR(result.data);
    notify.success("Status saved", `Now ${RECOMMENDATION_STATUS_LABEL[result.data.status]}.`);
  }

  const facts = [
    { label: "Type", value: RECOMMENDATION_TYPE_LABEL[r.type] },
    { label: "Received", value: shortDate(r.receivedDate) },
    { label: "Medium", value: r.medium ?? "–" },
    { label: "Entered by", value: `${r.enteredBy} (Level 1)` },
    ...(r.person ? [{ label: "Person commended", value: r.person }] : []),
    { label: "Status changed", value: r.statusChangedAt ? dateTime(r.statusChangedAt) : "Not yet" },
  ];

  return (
    <div className="flex max-w-[52rem] flex-col gap-4">
      <Card>
        <PillLink href="/l3/recommendations" className="self-start">
          <Icon name="prev" size={12} />
          All recommendations
        </PillLink>
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="font-display text-[1.6rem] leading-[1.15] tracking-[-0.035em]">{r.title}</h2>
            <Chip tone={RECOMMENDATION_TONE[r.status]}>{RECOMMENDATION_STATUS_LABEL[r.status]}</Chip>
          </div>
          <p className={`mt-1 ${muted}`}>Entered {dateTime(r.createdAt)}</p>
        </div>
        <dl className="m-0 grid grid-cols-2 gap-x-4 gap-y-3 rounded-[1.25rem] bg-[#f7f4f5] p-4 sm:grid-cols-3">
          {facts.map((f) => (
            <div key={f.label}>
              <dt className="text-[0.69rem] font-bold text-muted">{f.label}</dt>
              <dd className="m-0 mt-0.5 text-[0.81rem] font-extrabold">{f.value}</dd>
            </div>
          ))}
        </dl>
        <p className="whitespace-pre-line text-[0.88rem] leading-[1.6]">{r.details}</p>
      </Card>

      <Card>
        <CardHeading title="Status" subtitle="Only Level 3 changes the status of a recommendation." />
        <ChoiceGroup
          label="Status"
          choices={choices}
          defaultValue={RECOMMENDATION_STATUS_LABEL[r.status]}
          onChange={([value]) => setStatus(offered.find((s) => RECOMMENDATION_STATUS_LABEL[s] === value) ?? r.status)}
        />
        {r.type === "commendation" ? (
          <p className={muted}>Commendation verified makes this commendation count for {r.person ?? "the person named"}&apos;s rating.</p>
        ) : (
          <p className={muted}>Recommendations never enter the case chain.</p>
        )}
        <div className="flex justify-end border-t border-[#f1ebed] pt-3.5">
          <PillButton primary className="!h-11 !px-6" disabled={busy || status === r.status} onClick={save}>
            <Icon name="check" size={14} />
            Save status
          </PillButton>
        </div>
      </Card>

      <Card>
        <CardHeading title="History" subtitle="From the audit trail · read-only" />
        {r.history.length === 0 && <Note>Nothing has been recorded for this recommendation.</Note>}
        <ul className="m-0 flex list-none flex-col p-0">
          {r.history.map((h) => (
            <li key={`${h.occurredAt}-${h.action}`} className="border-t border-[#f1ebed] py-2.5 first:border-t-0 first:pt-0">
              <span className="block text-[0.84rem] font-extrabold">
                {historyText(h)}
                {h.toStatus && (
                  <span className="font-bold text-slate-700">
                    {" "}
                    · {h.fromStatus ? `${RECOMMENDATION_STATUS_LABEL[h.fromStatus]} to ` : ""}
                    {RECOMMENDATION_STATUS_LABEL[h.toStatus]}
                  </span>
                )}
              </span>
              <span className={muted}>
                {h.actor ?? "Complainant"} · {dateTime(h.occurredAt)}
              </span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

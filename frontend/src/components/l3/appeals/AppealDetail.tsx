"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CharCount, Field, inputClass, textareaClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, Chip, PillButton, PillLink, muted } from "@/components/dashboard/ui";
import { OUTCOME_LABEL, dateTime } from "@/components/l2/format";
import type { DecisionOutcome } from "@/components/l2/types";
import { notify } from "@/lib/notify";
import { loadRatings } from "../ratings/api";
import { num } from "../ratings/format";
import type { Appeal, RatingRow } from "../types";
import { resolveAppeal } from "./api";

const MAX_TEXT = 2000;

// One appeal (UI-L3-10). While it is open, Level 3 resolves it: leave the complaint as it is, correct its outcome,
// move it to the person it was really about, or both. The rating is recalculated at once.
export function AppealDetail({ initial }: { initial: Appeal }) {
  const [a, setA] = useState(initial);
  const [outcome, setOutcome] = useState<DecisionOutcome | "">("");
  const [target, setTarget] = useState<RatingRow | null>(null);
  const [resolution, setResolution] = useState("");
  const [busy, setBusy] = useState(false);

  async function resolve() {
    setBusy(true);
    const result = await resolveAppeal(a.id, {
      resolution: resolution.trim(),
      outcome: outcome || null,
      relinkToPersonId: target?.personId ?? null,
    });
    setBusy(false);
    if (!result.ok) return notify.error("Could not resolve the appeal", result.message);
    setA(result.data);
    notify.success("Appeal resolved", "The rating has been recalculated.");
  }

  const open = a.status === "open";
  return (
    <div className="flex max-w-[52rem] flex-col gap-4">
      <Card>
        <PillLink href="/l3/appeals" className="self-start">
          <Icon name="prev" size={12} />
          All appeals
        </PillLink>
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 className="font-display text-[1.6rem] leading-[1.15] tracking-[-0.035em]">{a.personName}</h2>
          <Chip tone={open ? "warn" : "ok"}>{open ? "Open" : "Resolved"}</Chip>
        </div>
        <p className={muted}>
          Recorded by {a.recordedBy} · {dateTime(a.lodgedAt)}
        </p>
        <dl className="m-0 grid grid-cols-2 gap-x-4 gap-y-3 rounded-[1.25rem] bg-[#f7f4f5] p-4 sm:grid-cols-4">
          <Fact label="Disputed complaint" value={a.reference ?? "None, the rating in general"} />
          <Fact label="Severity" value={a.severity ?? "–"} />
          <Fact label="Outcome now" value={a.outcome ? OUTCOME_LABEL[a.outcome] : "–"} />
          <Fact label="Score" value={a.scoreBefore === null ? "–" : a.scoreAfter === null ? num(a.scoreBefore) : `${num(a.scoreBefore)} to ${num(a.scoreAfter ?? a.scoreBefore)}`} />
        </dl>
        <div>
          <p className="text-[0.69rem] font-bold text-muted">What is disputed</p>
          <p className="mt-1 whitespace-pre-line text-[0.88rem] leading-[1.6]">{a.reason}</p>
        </div>
        <Link href={`/l3/ratings/${a.personId}`} className="focus-ring self-start text-[0.84rem] font-extrabold text-crimson-hover hover:underline">
          Open {a.personName}&apos;s rating
        </Link>
      </Card>

      {open ? (
        <Card>
          <CardHeading title="Resolve the appeal" subtitle="Every correction goes to the audit trail." />
          {a.caseId !== null ? (
            <>
              <Field label="Outcome of the complaint" htmlFor="resolve-outcome">
                <select id="resolve-outcome" className={inputClass} value={outcome} onChange={(e) => setOutcome(e.target.value as DecisionOutcome | "")}>
                  <option value="">Leave as it is ({a.outcome ? OUTCOME_LABEL[a.outcome] : "–"})</option>
                  {(Object.keys(OUTCOME_LABEL) as DecisionOutcome[])
                    .filter((o) => o !== a.outcome)
                    .map((o) => (
                      <option key={o} value={o}>
                        Change to {OUTCOME_LABEL[o]}
                      </option>
                    ))}
                </select>
              </Field>
              <PersonPicker exclude={a.personId} chosen={target} onChoose={setTarget} />
            </>
          ) : (
            <Note>This appeal is not about a complaint, so there is nothing to correct. Record what was found.</Note>
          )}
          <Field label="What was decided, and why" htmlFor="resolve-text">
            <textarea id="resolve-text" className={textareaClass} maxLength={MAX_TEXT} value={resolution} onChange={(e) => setResolution(e.target.value)} />
            <CharCount value={resolution} max={MAX_TEXT} />
          </Field>
          <div className="flex justify-end border-t border-[#f1ebed] pt-3.5">
            <PillButton primary className="!h-11 !px-6" disabled={busy || !resolution.trim()} onClick={resolve}>
              <Icon name="check" size={14} />
              Resolve appeal
            </PillButton>
          </div>
        </Card>
      ) : (
        <Card>
          <CardHeading title="Resolution" subtitle={`${a.resolvedBy ?? "Level 3"} · ${a.resolvedAt ? dateTime(a.resolvedAt) : ""}`} />
          <p className="whitespace-pre-line text-[0.88rem] leading-[1.6]">{a.resolution}</p>
        </Card>
      )}
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[0.69rem] font-bold text-muted">{label}</dt>
      <dd className="m-0 mt-0.5 text-[0.81rem] font-extrabold">{value}</dd>
    </div>
  );
}

// Search the rated people by name to move the complaint to one of them.
function PersonPicker({ exclude, chosen, onChoose }: { exclude: number; chosen: RatingRow | null; onChoose: (p: RatingRow | null) => void }) {
  const [typed, setTyped] = useState("");
  const [found, setFound] = useState<RatingRow[]>([]);

  useEffect(() => {
    const term = typed.trim();
    if (term.length < 2) return;
    let current = true;
    const timer = setTimeout(() => {
      void loadRatings({ search: term, personType: "", band: "", page: 1 }).then((result) => {
        if (current && result.ok) setFound(result.data.items.filter((p) => p.personId !== exclude));
      });
    }, 300);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [typed, exclude]);

  if (chosen) {
    return (
      <div className="flex flex-col gap-[0.4rem]">
        <span className="text-[0.78rem] font-bold">Move the complaint to</span>
        <div className="flex items-center justify-between gap-3 rounded-[0.9rem] bg-field px-[0.9rem] py-2.5 text-[0.88rem] font-extrabold">
          {chosen.name}
          <button type="button" className="focus-ring cursor-pointer text-[0.78rem] font-bold text-crimson hover:underline" onClick={() => onChoose(null)}>
            Remove
          </button>
        </div>
      </div>
    );
  }
  return (
    <Field label="Move the complaint to another person (optional)" htmlFor="resolve-person">
      <input id="resolve-person" type="search" className={inputClass} placeholder="Search a driver, conductor or staff member" value={typed} onChange={(e) => setTyped(e.target.value)} />
      {typed.trim().length >= 2 && found.length > 0 && (
        <ul className="m-0 flex max-h-48 list-none flex-col overflow-y-auto rounded-[0.9rem] border border-[#f1ebed] p-0">
          {found.map((p) => (
            <li key={p.personId}>
              <button type="button" className="focus-ring w-full cursor-pointer px-3 py-2 text-left text-[0.84rem] hover:bg-[#faf6f7]" onClick={() => onChoose(p)}>
                <b className="font-extrabold">{p.name}</b> <span className={muted}>· score {num(p.score)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Field>
  );
}

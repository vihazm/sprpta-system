"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { ConfirmDialog } from "@/components/dashboard/ConfirmDialog";
import { Card, Chip, PillButton, eyebrow, muted } from "@/components/dashboard/ui";
import { notify } from "@/lib/notify";
import { deleteSuggestion } from "./api";
import { StatusTimeline } from "./StatusTimeline";
import { StepBar } from "./StepBar";
import { formatDate } from "./status";
import { KIND_LABEL, SUGGESTION_STEPS, suggestionNext, suggestionTone } from "./suggestionStatus";
import type { PortalSuggestion } from "./types";

/**
 * My suggestions: the complainant's improvement suggestions and commendations, each followed in four simple steps.
 * While Level 1 has not checked one, it can still be deleted.
 */
export function MySuggestions({ suggestions: initial, selectedId }: { suggestions: PortalSuggestion[]; selectedId: number | null }) {
  const [suggestions, setSuggestions] = useState(initial);
  const [picked, setPicked] = useState<number | null>(selectedId);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const current = suggestions.find((s) => s.id === picked) ?? suggestions[0];
  const open = suggestions.filter((s) => s.outcome === "open").length;

  async function remove() {
    if (!current) return;
    setBusy(true);
    const result = await deleteSuggestion(current.id);
    setBusy(false);
    setAsking(false);
    if (!result.ok) return notify.error("Not deleted", result.message);
    notify.success("Deleted", "It is no longer in your list.");
    setPicked(null);
    setSuggestions((list) => list.filter((s) => s.id !== current.id));
  }

  if (!current) return <Empty />;
  const next = suggestionNext(current);
  const praise = current.kind === "commendation";

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className={eyebrow}>My suggestions</p>
          <h1 className="mt-1.5 font-display text-[2.3rem] leading-[1.08] tracking-[-0.035em] max-[599px]:text-[1.8rem]">
            Ideas and praise you sent
          </h1>
          <p className={`mt-2 ${muted}`}>
            {suggestions.length} sent · {open} still open
          </p>
        </div>
        <Link
          href="/cp/new-suggestion"
          className="focus-ring inline-flex h-11 items-center rounded-[0.95rem] bg-crimson px-5 text-[0.88rem] font-extrabold text-white transition-colors hover:bg-crimson-hover"
        >
          New suggestion
        </Link>
      </div>

      <div className="flex flex-wrap items-start gap-5">
        <Card className="flex-[1_1_20rem] !gap-3">
          <h2 className="font-display text-[1.15rem] leading-[1.2]">What you sent</h2>
          <ul className="m-0 flex list-none flex-col gap-2.5 p-0">
            {suggestions.map((s) => (
              <li key={s.id}>
                <button
                  type="button"
                  aria-pressed={s.id === current.id}
                  onClick={() => setPicked(s.id)}
                  className={`focus-ring flex w-full cursor-pointer flex-col gap-2.5 rounded-[1.1rem] border-0 p-3.5 text-left transition-shadow ${
                    s.id === current.id ? "bg-white shadow-[0_0_0_2px_#b3112f]" : "bg-[#f7f4f5] hover:bg-[#f0eced]"
                  }`}
                >
                  <span className="text-[0.9rem] font-bold text-ink">{s.title}</span>
                  <span className="flex">
                    <Chip tone={suggestionTone(s)}>{s.statusLabel}</Chip>
                  </span>
                  <StepBar complaint={s} />
                  <span className={muted}>
                    {KIND_LABEL[s.kind]} · {formatDate(s.submittedAt)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Card>

        <Card className="flex-[1.7_1_26rem] !gap-0 !p-0">
          <div className="flex flex-wrap items-start justify-between gap-2.5 px-[1.9rem] pb-5 pt-[1.9rem]">
            <div className="min-w-0 flex-[1_1_16rem]">
              <p className={eyebrow}>{KIND_LABEL[current.kind]}</p>
              <h2 className="mt-1.5 font-display text-[1.6rem] leading-[1.2]">{current.title}</h2>
            </div>
            <Chip tone={suggestionTone(current)} large>
              {current.statusLabel}
            </Chip>
          </div>

          <Block title="Progress">
            <StatusTimeline complaint={current} steps={SUGGESTION_STEPS} />
            <div className="rounded-[1.1rem] bg-[#f7f4f5] px-[1.1rem] py-[0.95rem]">
              <p className="text-[0.88rem] font-extrabold">{next.title}</p>
              <p className={`mt-1 ${muted}`}>{next.detail}</p>
            </div>
          </Block>

          {praise && current.personNote && (
            <Block title="Who you praised">
              <p className="m-0 text-[0.9rem] font-bold">{current.personNote}</p>
            </Block>
          )}

          <Block title="What you wrote">
            <p className="m-0 whitespace-pre-wrap text-[0.9rem] leading-[1.6] text-slate-ink">{current.details}</p>
          </Block>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#efe9eb] px-[1.9rem] py-4">
            <p className={`m-0 max-w-[26rem] ${muted}`}>
              Sent on {formatDate(current.submittedAt)}. Staff notes and internal steps are not shown here.
            </p>
            {current.canDelete && <PillButton onClick={() => setAsking(true)}>Delete</PillButton>}
          </div>
        </Card>
      </div>

      {asking && (
        <ConfirmDialog
          title={praise ? "Delete this commendation?" : "Delete this suggestion?"}
          confirmLabel="Delete"
          busy={busy}
          onConfirm={() => void remove()}
          onCancel={() => setAsking(false)}
        >
          SPRPTA has not checked “{current.title}” yet, so you can still delete it. It will disappear from your list and
          SPRPTA staff will not see it. SPRPTA keeps a record that it was sent and deleted.
        </ConfirmDialog>
      )}
    </div>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4 border-t border-[#efe9eb] px-[1.9rem] py-5">
      <h3 className="m-0 text-[0.69rem] font-bold uppercase tracking-[0.09em] text-muted">{title}</h3>
      {children}
    </section>
  );
}

function Empty() {
  return (
    <Card className="items-start gap-3 !p-8">
      <p className={eyebrow}>My suggestions</p>
      <h1 className="font-display text-[1.7rem] leading-[1.15]">You have not sent a suggestion yet</h1>
      <p className="max-w-[30rem] text-[0.9rem] leading-[1.5] text-muted">
        Have an idea to improve the service, or want to praise someone who did well? Send it here and follow it step by
        step.
      </p>
      <Link
        href="/cp/new-suggestion"
        className="focus-ring mt-1 inline-flex h-12 items-center rounded-[0.95rem] bg-crimson px-6 text-[0.9rem] font-extrabold text-white transition-colors hover:bg-crimson-hover"
      >
        Send your first suggestion
      </Link>
    </Card>
  );
}

"use client";

import Link from "next/link";
import { useState, type FormEvent, type ReactNode } from "react";
import { CharCount, inputClass, textareaClass } from "@/components/dashboard/controls";
import { Icon, type IconName } from "@/components/dashboard/icons";
import { Card, eyebrow, muted } from "@/components/dashboard/ui";
import { FieldError } from "@/components/login/FieldError";
import { notify } from "@/lib/notify";
import { submitSuggestion } from "./api";
import { KIND_LABEL } from "./suggestionStatus";
import type { PortalSuggestion, SuggestionKind } from "./types";

const TITLE_MAX = 120;
const DETAILS_MAX = 5000;
const PERSON_MAX = 300;

const KINDS: { kind: SuggestionKind; icon: IconName; note: string }[] = [
  { kind: "improvement", icon: "bulb", note: "An idea to make bus or trishaw services better." },
  { kind: "commendation", icon: "sparkle", note: "Praise for a driver, conductor or staff member who did well." },
];

/**
 * New suggestion: an improvement suggestion or a commendation about a person (the portal side of UC-L1-11).
 * Like a portal complaint, Level 1 checks it first; then it joins the recommendation register for Level 2 and 3.
 */
export function NewSuggestionForm({ initialKind = "improvement" }: { initialKind?: SuggestionKind }) {
  const [kind, setKind] = useState<SuggestionKind>(initialKind);
  const [title, setTitle] = useState("");
  const [details, setDetails] = useState("");
  const [personNote, setPersonNote] = useState("");
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<PortalSuggestion | null>(null);
  const praise = kind === "commendation";

  const errors = {
    title: title.trim() ? "" : "Give it a short title.",
    details: details.trim() ? "" : praise ? "Say what they did well." : "Describe your suggestion.",
    person: !praise || personNote.trim() ? "" : "Say who you would like to praise.",
  };
  const shown = (message: string) => (tried ? message : "");

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (Object.values(errors).some(Boolean)) {
      return notify.error("Check the form", "Fill in the fields marked in red.");
    }
    setBusy(true);
    const result = await submitSuggestion({ kind, title, details, personNote });
    setBusy(false);
    if (!result.ok) return notify.error(praise ? "Commendation not sent" : "Suggestion not sent", result.message);
    notify.success(praise ? "Commendation sent" : "Suggestion sent", "SPRPTA will check it first.");
    setSent(result.data);
  }

  if (sent) return <Sent suggestion={sent} />;

  return (
    <form noValidate onSubmit={onSubmit} className="flex max-w-[56rem] flex-col gap-5">
      <div>
        <p className={eyebrow}>New suggestion</p>
        <h1 className="mt-1.5 font-display text-[2.3rem] leading-[1.08] tracking-[-0.035em] max-[599px]:text-[1.8rem]">
          Share an idea or praise someone
        </h1>
        <p className={`mt-2 ${muted}`}>SPRPTA management reads every suggestion and commendation after a first check.</p>
      </div>

      <Section n={1} title="What would you like to send?">
        <div role="radiogroup" aria-label="Kind of suggestion" className="grid grid-cols-[repeat(auto-fit,minmax(15rem,1fr))] gap-3">
          {KINDS.map((k) => {
            const on = k.kind === kind;
            return (
              <button
                key={k.kind}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => setKind(k.kind)}
                className={`focus-ring flex cursor-pointer items-start gap-3 rounded-[1.1rem] border-0 p-4 text-left transition-shadow ${
                  on ? "bg-white shadow-[0_0_0_2px_#b3112f]" : "bg-[#f7f4f5] hover:bg-[#f0eced]"
                }`}
              >
                <span
                  className={`grid size-[2.4rem] flex-none place-items-center rounded-xl ${
                    on ? "bg-crimson text-white" : "bg-white text-crimson"
                  }`}
                >
                  <Icon name={k.icon} size={19} />
                </span>
                <span>
                  <span className="block text-[0.92rem] font-extrabold text-ink">{KIND_LABEL[k.kind]}</span>
                  <span className={`mt-0.5 block ${muted}`}>{k.note}</span>
                </span>
              </button>
            );
          })}
        </div>
      </Section>

      <Section n={2} title={praise ? "Who and what they did" : "Your suggestion"}>
        {praise && (
          <Field label="Who would you like to praise?" id="sg-person" error={shown(errors.person)}>
            <input
              id="sg-person"
              className={inputClass}
              placeholder="A name if you know it, their role, the bus number and the route"
              maxLength={PERSON_MAX}
              value={personNote}
              onChange={(e) => setPersonNote(e.target.value)}
              aria-invalid={!!shown(errors.person)}
              aria-describedby="sg-person-err"
            />
          </Field>
        )}
        <Field label="Title" id="sg-title" error={shown(errors.title)}>
          <input
            id="sg-title"
            className={inputClass}
            placeholder={praise ? "For example: A kind and careful conductor" : "For example: A shelter at the bus stand"}
            maxLength={TITLE_MAX}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            aria-invalid={!!shown(errors.title)}
            aria-describedby="sg-title-err"
          />
        </Field>
        <Field label={praise ? "What did they do well?" : "Describe your suggestion"} id="sg-details" error={shown(errors.details)}>
          <textarea
            id="sg-details"
            className={`${textareaClass} !h-[8rem]`}
            placeholder={
              praise ? "What happened, when and where" : "What should change, where, and how it would help passengers"
            }
            maxLength={DETAILS_MAX}
            value={details}
            onChange={(e) => setDetails(e.target.value)}
            aria-invalid={!!shown(errors.details)}
            aria-describedby="sg-details-err"
          />
          <CharCount value={details} max={DETAILS_MAX} />
        </Field>
      </Section>

      <div className="sticky bottom-3 z-10 flex flex-wrap items-center justify-between gap-3 rounded-[1.4rem] bg-white/95 px-5 py-3.5 shadow-[0_18px_40px_-16px_rgba(60,20,30,0.35),0_0_0_1px_rgba(60,20,30,0.06)] backdrop-blur-md">
        <p className={`max-w-[26rem] ${muted}`}>
          Your name and contact come from your account. A Level 1 officer checks it before it reaches management.
        </p>
        <div className="flex gap-2.5">
          <Link
            href="/cp/dashboard"
            className="focus-ring inline-flex h-12 items-center rounded-[0.95rem] bg-white px-6 text-[0.9rem] font-bold text-slate-ink shadow-[0_0_0_1px_rgba(60,20,30,0.08)] transition-colors hover:bg-field"
          >
            Cancel
          </Link>
          <button
            type="submit"
            disabled={busy}
            className="focus-ring h-12 cursor-pointer rounded-[0.95rem] bg-crimson px-6 text-[0.9rem] font-extrabold text-white transition-colors hover:bg-crimson-hover disabled:cursor-wait disabled:opacity-70"
          >
            {busy ? "Sending…" : praise ? "Send commendation" : "Send suggestion"}
          </button>
        </div>
      </div>
    </form>
  );
}

function Section({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <Card className="!flex-row !gap-[1.1rem] !p-[1.6rem] max-[599px]:!flex-col max-[599px]:!gap-3">
      <span className="grid size-[1.9rem] flex-none place-items-center rounded-[0.65rem] bg-crimson text-[0.8rem] font-extrabold text-white">
        {n}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-4">
        <h2 className="font-display text-[1.25rem] leading-[1.2]">{title}</h2>
        {children}
      </div>
    </Card>
  );
}

function Field({ label, id, error, children }: { label: string; id: string; error: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-[0.4rem]">
      <label htmlFor={id} className="text-[0.78rem] font-bold text-ink">
        {label}
        <span className="text-crimson"> *</span>
      </label>
      {children}
      <FieldError id={`${id}-err`} message={error} />
    </div>
  );
}

/** What the person sees right after sending. */
function Sent({ suggestion }: { suggestion: PortalSuggestion }) {
  const praise = suggestion.kind === "commendation";
  return (
    <Card className="max-w-[40rem] items-start gap-4 !p-9">
      <span className="grid size-16 place-items-center rounded-full bg-emerald-50 text-[1.8rem] font-extrabold text-emerald-800" aria-hidden="true">
        ✓
      </span>
      <h1 className="font-display text-[2rem] leading-[1.1]">{praise ? "Commendation sent" : "Suggestion sent"}</h1>
      <p className="max-w-[30rem] text-[0.92rem] leading-[1.55] text-muted">
        Thank you. SPRPTA staff will check it first, and then it goes to SPRPTA management. You can follow it under My
        activity.
      </p>
      <div className="mt-1 flex flex-wrap gap-2.5">
        <Link
          href={`/cp/activity?tab=suggestions&id=${suggestion.id}`}
          className="focus-ring inline-flex h-12 items-center rounded-[0.95rem] bg-crimson px-6 text-[0.9rem] font-extrabold text-white transition-colors hover:bg-crimson-hover"
        >
          View in My activity
        </Link>
        <Link
          href="/cp/dashboard"
          className="focus-ring inline-flex h-12 items-center rounded-[0.95rem] bg-field px-6 text-[0.9rem] font-bold text-slate-ink transition-colors hover:bg-[#e7e8eb]"
        >
          Back to dashboard
        </Link>
      </div>
    </Card>
  );
}

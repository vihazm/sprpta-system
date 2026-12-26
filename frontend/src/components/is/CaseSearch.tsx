"use client";

import { useCallback, useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import { inputClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { Card, eyebrow, muted } from "@/components/dashboard/ui";
import { FieldError } from "@/components/login/FieldError";
import { notify } from "@/lib/notify";
import { loadCase, searchCase } from "./api";
import { CaseView } from "./CaseView";
import { copyReference } from "./copy";
import { forgetOldDrafts, readDraft } from "./draft";
import { MarkDoneDialog } from "./MarkDoneDialog";
import { caseIdFrom } from "./query";
import { QrScanner, canScan } from "./QrScanner";
import type { IsCase } from "./types";

const subscribe = () => () => undefined;

/**
 * Case search (UI-IS-01 and UI-IS-02): the ground staff's home. Type, paste or scan a case ID, see what was decided,
 * and when the action has been carried out mark it done. On a phone the case sits below the search and the
 * "Mark as done" button stays at the bottom of the screen.
 */
export function CaseSearch({
  initial,
  initialQuery,
  initialError,
  userId,
}: {
  initial: IsCase | null;
  initialQuery: string;
  initialError: string;
  userId: number; // whose unfinished notes to look for
}) {
  const [query, setQuery] = useState(initialQuery);
  const [current, setCurrent] = useState<IsCase | null>(initial);
  const [error, setError] = useState(initialError);
  const [busy, setBusy] = useState(false);
  const [seen, setSeen] = useState<IsCase[]>(initial ? [initial] : []);
  const [scanning, setScanning] = useState(false);
  const [marking, setMarking] = useState(false);
  // Only a browser that can read QR codes shows the scan button (the server renders without it).
  const scanOk = useSyncExternalStore(subscribe, canScan, () => false);
  // Read again on every render, so it is up to date when the form is closed.
  const started = useSyncExternalStore(subscribe, () => !!current?.canMarkDone && readDraft(userId, current.id) !== null, () => false);

  useEffect(forgetOldDrafts, []);

  async function find(text: string) {
    const id = caseIdFrom(text);
    if (!id) return setError("Enter the case ID.");
    setBusy(true);
    const result = await searchCase(id);
    setBusy(false);
    if (!result.ok) {
      setCurrent(null);
      return setError(result.status === 404 ? `No case was found for “${id}”. Check the case ID on the document.` : result.message);
    }
    setError("");
    setCurrent(result.data);
    setSeen((list) => [result.data, ...list.filter((c) => c.id !== result.data.id)].slice(0, 4));
  }

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!busy) void find(query);
  }

  async function paste() {
    try {
      const text = await navigator.clipboard.readText();
      if (!text.trim()) return notify.error("Nothing to paste", "Copy the case ID first.");
      const id = caseIdFrom(text);
      setQuery(id);
      void find(id);
    } catch {
      notify.error("Could not paste", "Press and hold in the box and choose Paste instead.");
    }
  }

  const scanned = useCallback((text: string) => {
    setScanning(false);
    const id = caseIdFrom(text);
    setQuery(id);
    void find(id);
  }, []); // find only uses setters, so it never goes stale

  async function refresh() {
    if (!current) return;
    const fresh = await loadCase(current.id);
    if (!fresh.ok) return;
    setCurrent(fresh.data);
    setSeen((list) => list.map((c) => (c.id === fresh.data.id ? fresh.data : c)));
  }

  async function done(updated: IsCase, notAttached: string[]) {
    setMarking(false);
    const fresh = await loadCase(updated.id); // again, now that its photos are attached
    const next = fresh.ok ? fresh.data : updated;
    setCurrent(next);
    setSeen((list) => list.map((c) => (c.id === next.id ? next : c)));
    notify.success("Marked as done", `${next.reference} now waits for the officer's approval.`);
    if (notAttached.length) notify.error("Some photos were not attached", notAttached.join(" "));
  }

  return (
    <div className="flex flex-col gap-5">
      <div>
        <p className={eyebrow}>Case search</p>
        <h1 className="mt-1.5 font-display text-[2.3rem] leading-[1.08] tracking-[-0.035em] max-[599px]:text-[1.8rem]">Find a case</h1>
      </div>

      <div className="flex flex-wrap items-start gap-5">
        <Card className="flex-[1_1_20rem] max-[899px]:flex-[1_1_100%] min-[900px]:max-w-[22rem]">
          <form noValidate onSubmit={onSubmit} className="flex flex-col gap-3">
            <label htmlFor="is-q" className="text-[0.84rem] font-bold">
              Case ID
            </label>
            <input
              id="is-q"
              className={`${inputClass} !h-[3.4rem] !text-[1.05rem] !font-bold`}
              autoComplete="off"
              autoCapitalize="characters"
              inputMode="text"
              placeholder="e.g. 123"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-invalid={!!error}
              aria-describedby="is-q-err"
            />
            <FieldError id="is-q-err" message={error} />
            <button
              type="submit"
              disabled={busy}
              className="focus-ring h-[3.4rem] cursor-pointer rounded-[0.95rem] border-0 bg-crimson text-[0.95rem] font-extrabold text-white shadow-[0_14px_26px_-14px_rgba(179,17,47,0.85)] transition-colors hover:bg-crimson-hover disabled:cursor-wait disabled:opacity-70"
            >
              {busy ? "Searching…" : "Search"}
            </button>
            <div className={`grid gap-2.5 ${scanOk ? "grid-cols-2" : "grid-cols-1"}`}>
              <button
                type="button"
                onClick={() => void paste()}
                className="focus-ring inline-flex h-12 cursor-pointer items-center justify-center gap-2 rounded-[0.95rem] border-0 bg-field text-[0.86rem] font-bold text-slate-ink transition-colors hover:bg-[#e7e8eb]"
              >
                <Icon name="copy" size={15} />
                Paste
              </button>
              {scanOk ? (
                <button
                  type="button"
                  onClick={() => setScanning(true)}
                  className="focus-ring inline-flex h-12 cursor-pointer items-center justify-center gap-2 rounded-[0.95rem] border-0 bg-field text-[0.86rem] font-bold text-slate-ink transition-colors hover:bg-[#e7e8eb]"
                >
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2M7 12h10" />
                  </svg>
                  Scan QR
                </button>
              ) : null}
            </div>
          </form>
          <p className={muted}>
            The case ID is on the solution document. You can type just the last numbers, paste it, or scan the QR code.
            {!scanOk && " To scan, open the phone's camera and point it at the code."}
          </p>

          {seen.length > 0 && (
            <div className="flex flex-col gap-2 border-t border-[#efe9eb] pt-3.5">
              <p className={eyebrow}>Searched in this visit</p>
              {seen.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => {
                    setQuery(c.reference);
                    setCurrent(c);
                    setError("");
                  }}
                  className="focus-ring w-full cursor-pointer rounded-[1rem] border-0 bg-[#f7f4f5] px-3.5 py-3 text-left transition-colors hover:bg-[#f0eced]"
                >
                  <span className="block text-[0.84rem] font-extrabold">{c.reference}</span>
                  <span className={`block ${muted}`}>{c.subject ?? c.action}</span>
                </button>
              ))}
            </div>
          )}
        </Card>

        <section className="flex min-w-0 flex-[2_1_26rem] flex-col gap-5" aria-live="polite">
          {current ? (
            <>
              <CaseView c={current} onCopy={() => void copyReference(current.reference)} onChange={() => void refresh()} />
              {current.canMarkDone && (
                <div className="sticky bottom-3 z-10 flex flex-wrap items-center justify-between gap-3 rounded-[1.4rem] bg-white/95 px-5 py-3.5 shadow-[0_18px_40px_-16px_rgba(60,20,30,0.35),0_0_0_1px_rgba(60,20,30,0.06)] backdrop-blur-md">
                  <p className={`m-0 max-w-[24rem] ${muted}`}>
                    {started
                      ? "You started to record this case. Your note is kept on this device."
                      : "Done carrying it out? Record it here. This cannot be undone from this portal."}
                  </p>
                  <button
                    type="button"
                    onClick={() => setMarking(true)}
                    className="focus-ring h-[3.2rem] cursor-pointer rounded-[0.95rem] border-0 bg-crimson px-7 text-[0.92rem] font-extrabold text-white transition-colors hover:bg-crimson-hover max-[599px]:w-full"
                  >
                    {started ? "Continue" : "Mark as done"}
                  </button>
                </div>
              )}
            </>
          ) : (
            <Card className="min-h-[14rem] items-center justify-center text-center">
              <p className="font-display text-[1.4rem] leading-[1.2]">Search for a case to begin</p>
              <p className={muted}>Its details and the action to carry out appear here.</p>
            </Card>
          )}
        </section>
      </div>

      {scanning && <QrScanner onResult={scanned} onClose={() => setScanning(false)} />}
      {marking && current && <MarkDoneDialog c={current} userId={userId} onDone={(u, failed) => void done(u, failed)} onClose={() => setMarking(false)} />}
    </div>
  );
}

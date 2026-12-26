"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Field, inputClass } from "@/components/dashboard/controls";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { StatBox } from "@/components/dashboard/StatBox";
import { Card, Chip, PillButton, eyebrow, muted } from "@/components/dashboard/ui";
import { notify } from "@/lib/notify";
import { listHandled, loadCase } from "./api";
import { CaseView, TONE } from "./CaseView";
import { copyReference } from "./copy";
import { ACTIONS, FIRST_VIEW, PERIODS, SHOW, SORTS, byMonth } from "./handled";
import { formatDay } from "./query";
import type { HandledCase, HandledPage, HandledQuery, IsCase } from "./types";
import { WorkSummary } from "./WorkSummary";

/**
 * My Work: the cases a ground staff member has marked done. Find, sort and filter it, see where each case is, and
 * open one to read what was decided and recorded, or to add proof while it still waits for approval.
 * On a phone or tablet the list and the open case take turns; on a wide screen they stand side by side, and the open
 * case stays in view while the list scrolls.
 */
export function MyWork({
  initial,
  initialCase,
  opened,
}: {
  initial: HandledPage;
  initialCase: IsCase | null;
  opened: boolean; // the address named this case, so a small screen starts on it
}) {
  const [query, setQuery] = useState<HandledQuery>(FIRST_VIEW);
  const [typed, setTyped] = useState("");
  const [data, setData] = useState(initial);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [current, setCurrent] = useState(initialCase);
  const [reading, setReading] = useState(opened);
  const latestList = useRef(0);
  const latestCase = useRef(0);
  const details = useRef<HTMLElement>(null);
  const list = useRef<HTMLDivElement>(null);

  async function show(change: Partial<HandledQuery>) {
    const next = { ...query, page: 1, ...change };
    const turn = ++latestList.current;
    setQuery(next);
    setLoading(true);
    const result = await listHandled(next);
    if (turn !== latestList.current) return; // a newer choice was made meanwhile
    setLoading(false);
    setError(result.ok ? "" : result.message);
    if (result.ok) setData(result.data);
  }

  const showLatest = useRef(show);
  useEffect(() => {
    showLatest.current = show;
  });

  useEffect(() => {
    const search = typed.trim();
    if (search === query.search) return;
    const timer = setTimeout(() => void showLatest.current({ search }), 300);
    return () => clearTimeout(timer);
  }, [typed, query.search]);

  async function open(id: number) {
    const turn = ++latestCase.current;
    const result = await loadCase(id);
    if (turn !== latestCase.current) return;
    if (!result.ok) return notify.error("Could not open the case", result.message);
    setCurrent(result.data);
    setReading(true);
    window.history.replaceState(null, "", `/is/my-work?id=${id}`); // a reload stays on this case
    requestAnimationFrame(() => {
      details.current?.scrollTo({ top: 0 });
      if (window.innerWidth < 1200) details.current?.scrollIntoView({ block: "start" }); // it replaced the list
    });
  }

  function backToList() {
    setReading(false);
    window.history.replaceState(null, "", "/is/my-work");
    requestAnimationFrame(() => list.current?.querySelector('[aria-pressed="true"]')?.scrollIntoView({ block: "center" }));
  }

  /** After proof was added: the open case, the counts and the row all change. */
  async function refresh() {
    if (!current) return;
    const [fresh] = await Promise.all([loadCase(current.id), show({ page: query.page })]);
    if (fresh.ok) setCurrent((c) => (c?.id === fresh.data.id ? fresh.data : c));
  }

  const { overall, counts } = data;
  const pages = Math.max(1, Math.ceil(data.total / data.pageSize));
  const narrowed = query.show !== null || query.action !== "" || query.period !== "all" || query.search !== "";

  function clear() {
    setTyped("");
    void show({ ...FIRST_VIEW, sort: query.sort });
  }

  return (
    <div className="flex flex-col gap-5">
      <div className={reading ? "max-[1199px]:hidden" : ""}>
        <p className={eyebrow}>My Work</p>
        <h1 className="mt-1.5 font-display text-[2.3rem] leading-[1.08] tracking-[-0.035em] max-[599px]:text-[1.8rem]">Your work so far</h1>
        <p className={`mt-2 ${muted}`}>Every case you marked as done. Only you see this list.</p>
      </div>

      {overall.all === 0 ? (
        <Empty />
      ) : (
        <>
          <Card className={`!gap-3 ${reading ? "max-[1199px]:hidden" : ""}`}>
            <div className="grid grid-cols-2 gap-3 min-[900px]:grid-cols-4">
              <StatBox label="Handled" value={String(overall.all)} note="Cases you marked as done" />
              <StatBox label="This month" value={String(data.thisMonth)} note="Carried out since the 1st" />
              <StatBox label="Awaiting approval" value={String(overall.waiting)} note="Done, not approved yet" />
              <StatBox label="Closed" value={String(overall.closed)} note="Approved and finished" />
            </div>
            {overall.noProof > 0 && query.show !== "no_proof" && (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-[1.1rem] bg-amber-50 px-4 py-3">
                <p className="m-0 text-[0.82rem] font-semibold text-amber-900">
                  {overall.noProof === 1 ? "1 case awaiting approval has" : `${overall.noProof} cases awaiting approval have`} no photo or receipt yet. You can still add one.
                </p>
                <PillButton
                  onClick={() => {
                    setTyped("");
                    void show({ ...FIRST_VIEW, show: "no_proof" });
                  }}
                >
                  Show {overall.noProof === 1 ? "it" : "them"}
                </PillButton>
              </div>
            )}
          </Card>

          <WorkSummary months={data.months} className={reading ? "max-[1199px]:hidden" : ""} />

          <div className="flex items-start gap-5 max-[1199px]:flex-col">
            <Card className={`w-full min-[1200px]:flex-[1_1_0] ${reading ? "max-[1199px]:hidden" : ""}`}>
              <label className="relative block">
                <span className="sr-only">Search your cases</span>
                <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted">
                  <Icon name="search" size={15} />
                </span>
                <input
                  type="search"
                  className={`${inputClass} !pl-10`}
                  placeholder="Case ID, vehicle, subject or note"
                  maxLength={100}
                  value={typed}
                  onChange={(e) => setTyped(e.target.value)}
                />
              </label>

              <Choice id="handled-sort" label="Sort by" value={query.sort} options={SORTS} onChange={(sort) => void show({ sort })} />
              <div className="grid grid-cols-2 gap-3">
                <Choice id="handled-period" label="Carried out" value={query.period} options={PERIODS} onChange={(period) => void show({ period })} />
                <Choice id="handled-action" label="Action" value={query.action} options={ACTIONS} onChange={(action) => void show({ action })} />
              </div>

              <div className="flex flex-wrap gap-2" role="group" aria-label="Show">
                {SHOW.map((tab) => (
                  <PillButton key={tab.label} primary={query.show === tab.value} onClick={() => void show({ show: tab.value })}>
                    {tab.label}
                    <span className="tabular-nums opacity-80">· {counts[tab.count]}</span>
                  </PillButton>
                ))}
              </div>

              {error && <Note tone="alert">{error}</Note>}

              <div ref={list} className={`flex flex-col gap-4 transition-opacity ${loading ? "opacity-60" : ""}`} aria-busy={loading}>
                {byMonth(data.items, query.sort).map((group) => (
                  <section key={group.heading} className="flex flex-col gap-2.5">
                    {group.heading && <h2 className={eyebrow}>{group.heading}</h2>}
                    <ul className="m-0 flex list-none flex-col gap-2.5 p-0">
                      {group.items.map((c) => (
                        <li key={c.id}>
                          <Row c={c} on={c.id === current?.id} onOpen={() => void open(c.id)} />
                        </li>
                      ))}
                    </ul>
                  </section>
                ))}
                {data.items.length === 0 && <p className="py-6 text-center text-[0.86rem] text-muted">None of your cases match.</p>}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#f1ebed] pt-3">
                <p className={muted} role="status">
                  {data.total} {data.total === 1 ? "case" : "cases"}
                  {pages > 1 && ` · page ${data.page} of ${pages}`}
                </p>
                <div className="flex flex-wrap gap-2">
                  {narrowed && <PillButton onClick={clear}>Clear filters</PillButton>}
                  {pages > 1 && (
                    <>
                      <PillButton disabled={loading || data.page <= 1} onClick={() => void show({ page: data.page - 1 })}>
                        <Icon name="prev" size={12} />
                        Previous
                      </PillButton>
                      <PillButton disabled={loading || data.page >= pages} onClick={() => void show({ page: data.page + 1 })}>
                        Next
                        <Icon name="next" size={12} />
                      </PillButton>
                    </>
                  )}
                </div>
              </div>
            </Card>

            {current && (
              <section
                ref={details}
                aria-label="The open case"
                className={`flex w-full min-w-0 scroll-mt-4 flex-col gap-5 min-[1200px]:sticky min-[1200px]:top-4 min-[1200px]:-m-3 min-[1200px]:max-h-[calc(100vh-2rem)] min-[1200px]:flex-[1.1_1_0] min-[1200px]:overflow-y-auto min-[1200px]:p-3 ${reading ? "" : "max-[1199px]:hidden"}`}
              >
                <div className="min-[1200px]:hidden">
                  <PillButton onClick={backToList}>
                    <Icon name="prev" size={12} />
                    Back to your cases
                  </PillButton>
                </div>
                <CaseView c={current} onCopy={() => void copyReference(current.reference)} onChange={() => void refresh()} />
              </section>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function Choice<T extends string>({
  id,
  label,
  value,
  options,
  onChange,
}: {
  id: string;
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}) {
  return (
    <Field label={label} htmlFor={id}>
      <select id={id} className={inputClass} value={value} onChange={(e) => onChange(e.target.value as T)}>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </Field>
  );
}

function Row({ c, on, onOpen }: { c: HandledCase; on: boolean; onOpen: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onOpen}
      className={`focus-ring flex w-full cursor-pointer flex-col gap-2 rounded-[1.1rem] border-0 p-3.5 text-left transition-shadow ${
        on ? "bg-white shadow-[0_0_0_2px_#b3112f]" : "bg-[#f7f4f5] hover:bg-[#f0eced]"
      }`}
    >
      <span className="flex w-full flex-wrap items-center justify-between gap-2">
        <span className="text-[0.8rem] font-extrabold text-crimson-hover">{c.reference}</span>
        <Chip tone={TONE[c.status]}>{c.statusLabel}</Chip>
      </span>
      <span className="text-[0.9rem] font-bold text-ink">{c.subject ?? "No subject"}</span>
      <span className={muted}>{[c.action, c.vehicle, c.area].filter(Boolean).join(" · ")}</span>
      <span className={muted}>
        Carried out {formatDay(c.carriedOutOn)}
        {c.approvedOn && ` · approved ${formatDay(c.approvedOn)}`}
        {" · "}
        {c.proofFiles === 0 ? "no proof" : `${c.proofFiles} proof ${c.proofFiles === 1 ? "file" : "files"}`}
      </span>
    </button>
  );
}

function Empty() {
  return (
    <Card className="items-start gap-3 !p-8">
      <h2 className="font-display text-[1.7rem] leading-[1.15]">You have not marked a case as done yet</h2>
      <p className="max-w-[30rem] text-[0.9rem] leading-[1.5] text-muted">
        Find a case by the ID on its solution document. Once you mark it as done, it is kept here.
      </p>
      <Link
        href="/is/cases"
        className="focus-ring mt-1 inline-flex h-12 items-center rounded-[0.95rem] bg-crimson px-6 text-[0.9rem] font-extrabold text-white transition-colors hover:bg-crimson-hover"
      >
        Go to case search
      </Link>
    </Card>
  );
}

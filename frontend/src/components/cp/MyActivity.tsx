"use client";

import Link from "next/link";
import { useState } from "react";
import { eyebrow, muted } from "@/components/dashboard/ui";
import { MyComplaints } from "./MyComplaints";
import { MySuggestions } from "./MySuggestions";
import type { PortalComplaint, PortalSuggestion } from "./types";

export type ActivityTab = "complaints" | "suggestions";

const TABS: { tab: ActivityTab; label: string; newLabel: string; newHref: string }[] = [
  { tab: "complaints", label: "Complaints", newLabel: "New complaint", newHref: "/cp/new-complaint" },
  { tab: "suggestions", label: "Suggestions", newLabel: "New suggestion", newHref: "/cp/new-suggestion" },
];

/**
 * My activity: everything the complainant sent, in two tabs. Complaints and suggestions are shown apart, each with
 * its own list, steps and details. ?tab= and ?id= open a tab and one item in it (links from the dashboard and forms).
 */
export function MyActivity({
  complaints,
  suggestions,
  tab: initialTab,
  selectedId,
}: {
  complaints: PortalComplaint[];
  suggestions: PortalSuggestion[];
  tab: ActivityTab;
  selectedId: number | null;
}) {
  const [tab, setTab] = useState<ActivityTab>(initialTab);
  const [counts, setCounts] = useState<Record<ActivityTab, number>>({
    complaints: complaints.length,
    suggestions: suggestions.length,
  });
  const lessOf = (which: ActivityTab) => () => setCounts((c) => ({ ...c, [which]: c[which] - 1 }));
  const current = TABS.find((t) => t.tab === tab) ?? TABS[0];

  function choose(next: ActivityTab) {
    setTab(next);
    // keep the address in step, so a reload or the back button stays on this tab
    window.history.replaceState(null, "", `/cp/activity?tab=${next}`);
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className={eyebrow}>My activity</p>
          <h1 className="mt-1.5 font-display text-[2.3rem] leading-[1.08] tracking-[-0.035em] max-[599px]:text-[1.8rem]">
            Follow what you sent
          </h1>
          <p className={`mt-2 ${muted}`}>
            {counts.complaints} {counts.complaints === 1 ? "complaint" : "complaints"} · {counts.suggestions}{" "}
            {counts.suggestions === 1 ? "suggestion" : "suggestions"}
          </p>
        </div>
        <Link
          href={current.newHref}
          className="focus-ring inline-flex h-11 items-center rounded-[0.95rem] bg-crimson px-5 text-[0.88rem] font-extrabold text-white transition-colors hover:bg-crimson-hover"
        >
          {current.newLabel}
        </Link>
      </div>

      <div
        role="tablist"
        aria-label="What you sent"
        className="flex w-fit max-w-full gap-1 rounded-[1.1rem] bg-white p-1.5 shadow-[0_0_0_1px_rgba(60,20,30,0.06)]"
      >
        {TABS.map((t) => {
          const on = t.tab === tab;
          return (
            <button
              key={t.tab}
              type="button"
              role="tab"
              id={`activity-tab-${t.tab}`}
              aria-selected={on}
              aria-controls={`activity-panel-${t.tab}`}
              onClick={() => choose(t.tab)}
              className={`focus-ring inline-flex h-10 cursor-pointer items-center gap-2 rounded-[0.8rem] border-0 px-5 text-[0.88rem] font-extrabold transition-colors ${
                on ? "bg-crimson text-white" : "bg-transparent text-slate-ink hover:bg-[#f7f4f5]"
              }`}
            >
              {t.label}
              <span
                className={`rounded-full px-2 py-0.5 text-[0.72rem] tabular-nums ${
                  on ? "bg-white/20 text-white" : "bg-[#f7f4f5] text-muted"
                }`}
              >
                {counts[t.tab]}
              </span>
            </button>
          );
        })}
      </div>

      {/* Both panels stay mounted, so each keeps the item that was picked when switching back and forth. */}
      <div role="tabpanel" id="activity-panel-complaints" aria-labelledby="activity-tab-complaints" hidden={tab !== "complaints"}>
        <MyComplaints
          complaints={complaints}
          selectedId={initialTab === "complaints" ? selectedId : null}
          onDeleted={lessOf("complaints")}
        />
      </div>
      <div role="tabpanel" id="activity-panel-suggestions" aria-labelledby="activity-tab-suggestions" hidden={tab !== "suggestions"}>
        <MySuggestions
          suggestions={suggestions}
          selectedId={initialTab === "suggestions" ? selectedId : null}
          onDeleted={lessOf("suggestions")}
        />
      </div>
    </div>
  );
}

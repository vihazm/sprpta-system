"use client";

import { useEffect, useRef, useState } from "react";
import { Note } from "@/components/dashboard/Note";
import { SEVERITY_LABEL, type Severity } from "@/components/dashboard/severity";
import { Card, CardHeading, PillButton, muted } from "@/components/dashboard/ui";
import { loadWorkload } from "../api";
import { Row, columnsFor, th } from "../CaseList";
import type { WorkloadData, WorkloadGroup, WorkloadGroupKey, WorkloadRow, WorkloadSection } from "../types";

const SEVERITIES: (Severity | null)[] = [null, "critical", "high", "medium", "low"];
const WEEK_DAYS = 7;
const SHOWN = 25; // rows a group shows before "Show all", so a long group does not bury the others

// The words of each group. The numbers come from the server (the due-soon days), so they are never repeated here.
function groupLabel(key: WorkloadGroupKey, dueSoonDays: number): string {
  switch (key) {
    case "overdue":
      return "Overdue";
    case "today":
      return "Due today";
    case "soon":
      return `Due soon: 1 to ${dueSoonDays} days`;
    case "week":
      return `${dueSoonDays + 1} to ${WEEK_DAYS} days`;
    default:
      return "Later";
  }
}

const GROUP_STYLE: Record<WorkloadGroupKey, string> = {
  overdue: "text-red-800",
  today: "text-amber-900",
  soon: "text-amber-800",
  week: "text-slate-700",
  later: "text-muted",
};

const SECTION_IDS = { decide: "needs-decision", implement: "with-ground-staff", approve: "needs-approval" };

// The workload board (UI-L2): what to deal with first today. Cases to decide and cases with the ground staff are
// grouped by the days left to their target; cases the ground staff marked done wait for the officer's approval.
export function WorkloadPage({ initial }: { initial?: WorkloadData }) {
  const [severity, setSeverity] = useState<Severity | null>(null);
  const [answer, setAnswer] = useState<{ severity: Severity | null; data?: WorkloadData; error?: string } | null>(
    initial ? { severity: null, data: initial } : null,
  );
  const firstViewShown = useRef(initial !== undefined);

  useEffect(() => {
    if (firstViewShown.current) {
      firstViewShown.current = false;
      return;
    }
    let current = true;
    void loadWorkload(severity).then((result) => {
      if (current) setAnswer(result.ok ? { severity, data: result.data } : { severity, error: result.message });
    });
    return () => {
      current = false;
    };
  }, [severity]);

  const data = answer?.data;
  const loading = answer?.severity !== severity;

  function scrollTo(id: string) {
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <CardHeading
            title="Workload"
            subtitle="What to deal with first today. Open a case to review it."
          />
          <div className="flex flex-wrap gap-2" role="group" aria-label="Severity">
            {SEVERITIES.map((s) => (
              <PillButton key={s ?? "all"} primary={severity === s} onClick={() => setSeverity(s)}>
                {s ? SEVERITY_LABEL[s] : "All severities"}
              </PillButton>
            ))}
          </div>
        </div>
        {answer?.error && <Note tone="alert">{answer.error}</Note>}
        {!data && !answer?.error && <p className="py-4 text-center text-[0.86rem] text-muted">Loading your workload…</p>}
        {data && (
          <div className={`grid gap-3 transition-opacity sm:grid-cols-2 xl:grid-cols-4 ${loading ? "opacity-60" : ""}`}>
            <Tile label="Overdue" value={data.overdue} tone="crit" onClick={() => scrollTo(SECTION_IDS.decide)} />
            <Tile
              label={`Due within ${data.dueSoonDays} days`}
              value={data.dueSoon}
              tone="warn"
              onClick={() => scrollTo(SECTION_IDS.decide)}
            />
            <Tile
              label="Waiting on ground staff"
              value={data.withGroundStaff}
              onClick={() => scrollTo(SECTION_IDS.implement)}
            />
            <Tile
              label="Waiting for my approval"
              value={data.waitingForApproval}
              onClick={() => scrollTo(SECTION_IDS.approve)}
            />
          </div>
        )}
      </Card>

      {data && (
        <div className={`flex flex-col gap-4 transition-opacity ${loading ? "opacity-60" : ""}`}>
          <GroupedSection
            id={SECTION_IDS.decide}
            title="Needs a decision"
            subtitle="Cases you have not decided yet, nearest target first."
            section={data.decide}
            dueSoonDays={data.dueSoonDays}
            empty="No case is waiting for your decision."
          />
          <GroupedSection
            id={SECTION_IDS.implement}
            title="With the ground staff"
            subtitle="Decided cases waiting for the implementing staff, against their close-by date."
            section={data.implement}
            dueSoonDays={data.dueSoonDays}
            empty="Nothing is waiting on the ground staff."
          />
          <Card>
            <div id={SECTION_IDS.approve} className="scroll-mt-4" />
            <CardHeading
              title="Needs my approval"
              subtitle="The ground staff marked these done. Approve them to close the case. Oldest first."
            />
            {data.approve.length === 0 ? (
              <Note>Nothing is waiting for your approval.</Note>
            ) : (
              <Rows rows={data.approve} />
            )}
          </Card>
        </div>
      )}
    </div>
  );
}

function Tile({
  label,
  value,
  tone,
  onClick,
}: {
  label: string;
  value: number;
  tone?: "crit" | "warn";
  onClick: () => void;
}) {
  const look =
    tone === "crit" && value > 0
      ? "bg-red-50 text-red-800 hover:bg-red-100/70"
      : tone === "warn" && value > 0
        ? "bg-amber-50 text-amber-900 hover:bg-amber-100/60"
        : "bg-[#f7f4f5] text-slate-ink hover:bg-[#f1ebed]";
  return (
    <button
      type="button"
      onClick={onClick}
      className={`focus-ring flex cursor-pointer flex-col gap-1 rounded-[1.1rem] px-4 py-3.5 text-left transition-colors ${look}`}
    >
      <span className="font-display text-[2rem] font-extrabold leading-none tracking-[-0.035em] tabular-nums">{value}</span>
      <span className="text-[0.8rem] font-bold">{label}</span>
    </button>
  );
}

function GroupedSection({
  id,
  title,
  subtitle,
  section,
  dueSoonDays,
  empty,
}: {
  id: string;
  title: string;
  subtitle: string;
  section: WorkloadSection;
  dueSoonDays: number;
  empty: string;
}) {
  return (
    <Card>
      <div id={id} className="scroll-mt-4" />
      <CardHeading title={title} subtitle={subtitle} action={<span className={muted}>{section.count} cases</span>} />
      {section.groups.length === 0 && <Note>{empty}</Note>}
      {section.groups.map((group) => (
        <Group key={group.key} group={group} dueSoonDays={dueSoonDays} />
      ))}
    </Card>
  );
}

function Group({ group, dueSoonDays }: { group: WorkloadGroup; dueSoonDays: number }) {
  const [all, setAll] = useState(false);
  const hidden = group.items.length - SHOWN;
  return (
    <div className="flex flex-col gap-1">
      <h4 className={`px-3 text-[0.8rem] font-extrabold uppercase tracking-[0.07em] ${GROUP_STYLE[group.key]}`}>
        {groupLabel(group.key, dueSoonDays)} <span className="tabular-nums opacity-80">· {group.count}</span>
      </h4>
      <Rows rows={all ? group.items : group.items.slice(0, SHOWN)} />
      {hidden > 0 && (
        <div className="px-3 pt-1">
          <PillButton onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${group.items.length}`}</PillButton>
        </div>
      )}
    </div>
  );
}

function Rows({ rows }: { rows: WorkloadRow[] }) {
  return (
    <div className="overflow-x-auto">
      <div className="min-w-[58rem]">
        <div className={`${columnsFor(true)} px-3 pb-1`}>
          <span className={th(true)}>Reference</span>
          <span className={th(true)}>Subject</span>
          <span className={th(true)}>Forwarded</span>
          <span className={th(true)}>Severity</span>
          <span className={th(true)}>Status</span>
          <span className={th(true)}>Next target</span>
        </div>
        <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
          {rows.map((row) => (
            <li key={row.id}>
              <Row c={row} wide on={false} />
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

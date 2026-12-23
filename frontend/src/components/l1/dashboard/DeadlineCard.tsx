"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Note } from "@/components/dashboard/Note";
import { OverdueBadge } from "@/components/dashboard/OverdueBadge";
import { Card, CardHeading, Chip, muted } from "@/components/dashboard/ui";
import { STATUS_TONE, statusLabel } from "@/components/l1/status";
import { loadDeadlines, type Deadlines } from "./DeadlineCard.api";

export type { Deadlines };

const day = (iso: string) => iso.split("-").reverse().join("/");

// Cases still with Level 1 that are late, due today or waiting, by the time targets the administrator sets.
export function DeadlineCard({
  trigger,
  initial,
  className = "",
}: {
  trigger: unknown; // changes when the dashboard numbers are read again
  initial?: Deadlines;
  className?: string;
}) {
  const [data, setData] = useState<Deadlines | undefined>(initial);
  const [failed, setFailed] = useState(false);
  const firstShown = useRef(initial !== undefined);

  useEffect(() => {
    if (firstShown.current) {
      firstShown.current = false;
      return;
    }
    let current = true;
    void loadDeadlines().then((result) => {
      if (!current) return;
      setFailed(!result.ok);
      if (result.ok) setData(result.data);
    });
    return () => {
      current = false;
    };
  }, [trigger]);

  return (
    <Card className={className}>
      <CardHeading
        title="Deadlines"
        subtitle={
          data
            ? `${data.late} late · ${data.due_today} due today · ${data.waiting} waiting`
            : failed
              ? "Could not load"
              : "Loading…"
        }
      />
      {failed && !data && <Note tone="alert">The deadlines could not be loaded. Refresh the page to try again.</Note>}
      {data && data.cases.length === 0 && <p className={muted}>Nothing is waiting with Level 1.</p>}
      <ul className="m-0 flex list-none flex-col p-0">
        {data?.cases.map((c) => (
          <li key={c.id} className="border-t border-[#f1ebed] first:border-t-0">
            <Link
              href={`/l1/new-complaint?id=${c.id}`}
              className="focus-ring flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-[0.78rem] hover:bg-[#fbf5f6]"
            >
              <b className="w-[9rem] flex-none text-[0.75rem] font-extrabold text-crimson-hover">
                {c.reference_number ?? "No reference"}
              </b>
              <span className="min-w-0 flex-1 truncate font-semibold">{c.subject ?? "No subject yet"}</span>
              <Chip tone={STATUS_TONE[statusLabel(c.status)]}>{statusLabel(c.status)}</Chip>
              {c.state === "late" ? (
                <OverdueBadge />
              ) : (
                c.state === "due_today" && <Chip tone="warn">Due today</Chip>
              )}
              <span className="w-[9.5rem] flex-none text-right text-muted">
                {c.due_date ? `Forward by ${day(c.due_date)}` : "Clock paused"}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <p className={muted}>
        Counted from the &ldquo;forward by&rdquo; time target of each severity. Incomplete cases are paused.
      </p>
    </Card>
  );
}

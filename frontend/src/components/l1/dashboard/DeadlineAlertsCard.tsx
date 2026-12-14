"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Card, Chip, muted } from "@/components/dashboard/ui";
import { api } from "@/lib/api-client";

type Alert = { key: string; level: "overdue" | "soon" | "info"; title: string; text: string; complaint_id: number; read: boolean };
type List = { items: Alert[]; unread: number; total: number };

// The same alerts as the bell in the side panel, in front of the officer on arrival: what is overdue, what is close, and
// the most urgent few. Nothing here is a finding about a complaint; it is a reminder of a time target.
export function DeadlineAlertsCard() {
  const [list, setList] = useState<List | "error" | null>(null);
  useEffect(() => {
    let current = true;
    void api<List>("/api/l1/notifications").then((r) => current && setList(r.ok ? r.data : "error"));
    return () => {
      current = false;
    };
  }, []);

  const items = Array.isArray((list as List | null)?.items) ? (list as List).items : [];
  const count = (level: Alert["level"]) => items.filter((a) => a.level === level).length;

  return (
    <Card>
      <h2 className="m-0 text-[1rem] font-extrabold text-ink">Deadline alerts</h2>
      {list === null && <p className={muted}>Checking the deadlines…</p>}
      {list === "error" && <p className={muted}>The alerts could not be loaded.</p>}
      {list && list !== "error" && (
        <>
          {list.total === 0 ? (
            <p className={muted}>No deadlines are close. Nothing is overdue.</p>
          ) : (
            <>
              <p className="m-0 flex flex-wrap items-center gap-2 text-[0.84rem]">
                <Chip tone="crit">{count("overdue")} overdue</Chip>
                <Chip tone="warn">{count("soon")} due soon</Chip>
                <Chip tone="info">{count("info")} to finish</Chip>
                {list.total > list.items.length && <span className={muted}>among the {list.items.length} most urgent of {list.total} alerts</span>}
              </p>
              <ul className="m-0 flex list-none flex-col p-0">
                {items.slice(0, 3).map((a) => (
                  <li key={a.key} className="flex flex-wrap items-baseline justify-between gap-2 border-t border-[#EEF0F3] py-2 text-[0.84rem]">
                    <span><b>{a.title}</b> <span className={muted}>{a.text}</span></span>
                    <Link href={`/l1/complaints/${a.complaint_id}`} className="font-bold text-crimson-hover">Open</Link>
                  </li>
                ))}
              </ul>
              <p className={muted}>Open Notifications in the side panel for the full list and to mark alerts as read.</p>
            </>
          )}
        </>
      )}
    </Card>
  );
}

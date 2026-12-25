"use client";

import { useEffect, useState } from "react";
import { muted } from "@/components/dashboard/ui";
import { loadHistory, type HistoryEntry } from "./api";
import { formatWhen } from "./format";

const ACTION: Record<string, string> = {
  create: "Account created",
  update: "Details changed",
  activate: "Activated",
  deactivate: "Deactivated",
  unlock: "Unlocked",
  password_reset: "Password reset",
  password_link_sent: "Set-password link sent",
  password_set: "Password set from the link",
};
const FIELD: Record<string, string> = { full_name: "name", login: "login", role: "role", area_id: "area" };

// Recent changes to one account, newest first, read from the audit trail. `version` reads it again after a change.
export function UserHistory({ userId, version }: { userId: number; version: number }) {
  const [entries, setEntries] = useState<HistoryEntry[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let current = true;
    void loadHistory(userId).then((result) => {
      if (!current) return;
      setFailed(!result.ok);
      if (result.ok) setEntries(result.data);
    });
    return () => {
      current = false;
    };
  }, [userId, version]);

  return (
    <div className="flex flex-col gap-2 border-t border-[#f1ebed] pt-3">
      <p className="text-[0.81rem] font-bold">Recent changes</p>
      {failed && <p className={muted}>The history could not be loaded.</p>}
      {entries?.length === 0 && <p className={muted}>No changes have been recorded yet.</p>}
      <ul className="m-0 flex max-h-44 list-none flex-col gap-1.5 overflow-y-auto p-0">
        {entries?.map((entry) => (
          <li key={entry.id} className="rounded-xl bg-[#f7f4f5] px-3 py-2 text-[0.75rem]">
            <b className="font-extrabold">{ACTION[entry.action] ?? entry.action}</b>
            {entry.changed.length > 0 && `: ${entry.changed.map((f) => FIELD[f] ?? f).join(", ")}`}
            <span className="block text-muted">
              {formatWhen(entry.occurredAt)} · {entry.actor ?? "Unknown"}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import { ChoiceGroup } from "@/components/dashboard/ChoiceGroup";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { Chip, PillButton, muted, type ChipTone } from "@/components/dashboard/ui";
import { STATUS_TONE, statusLabel } from "@/components/l1/status";
import { loadBusHistory, type BusHistoryRecord, type HistoryPeriod } from "./api";

const PERIODS: { value: string; period: HistoryPeriod }[] = [
  { value: "7 days", period: "7d" },
  { value: "30 days", period: "30d" },
  { value: "90 days", period: "90d" },
  { value: "12 months", period: "12m" },
  { value: "All", period: "all" },
];

const RISK_TONE: Record<BusHistoryRecord["risk"], ChipTone> = { Low: "ok", Moderate: "warn", High: "crit" };

const day = (iso: string) => iso.split("-").reverse().join("/");

// Earlier complaints about the chosen bus and its risk level. Counts only, and nothing here changes the complaint.
export function BusHistory({ number, excludeId }: { number: string; excludeId?: number }) {
  const [open, setOpen] = useState(false);
  const [period, setPeriod] = useState<HistoryPeriod>("12m");
  const [history, setHistory] = useState<BusHistoryRecord | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    let current = true;
    void loadBusHistory(number, period, excludeId).then((result) => {
      if (!current) return;
      setHistory(result.ok ? result.data : null);
      setError(result.ok ? null : result.message);
    });
    return () => {
      current = false;
    };
  }, [open, number, period, excludeId]);

  if (!open) {
    return (
      <PillButton className="self-start" onClick={() => setOpen(true)}>
        <Icon name="clock" />
        Bus history and risk
      </PillButton>
    );
  }

  return (
    <div className="flex flex-col gap-3 rounded-[1.25rem] border-[1.5px] border-crimson/25 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="inline-flex items-center gap-2 text-[0.95rem] font-extrabold">
          History of {number}
          {history && <Chip tone={RISK_TONE[history.risk]}>{history.risk} risk</Chip>}
        </p>
        <PillButton onClick={() => setOpen(false)}>
          <Icon name="close" size={12} />
          Close
        </PillButton>
      </div>

      <ChoiceGroup
        label="History period"
        choices={PERIODS.map((p) => ({ value: p.value }))}
        defaultValue={PERIODS.find((p) => p.period === period)?.value ?? ""}
        onChange={([value]) => setPeriod(PERIODS.find((p) => p.value === value)?.period ?? "12m")}
      />

      {error && <Note tone="alert">{error}</Note>}
      {!history && !error && <p className={muted}>Loading…</p>}

      {history && (
        <>
          <p className={muted}>{history.risk_reason}</p>
          {history.total === 0 ? (
            <p className="text-[0.81rem]">No registered complaints in this period.</p>
          ) : (
            <div className="flex flex-col gap-2 text-[0.81rem]">
              <div className="flex flex-wrap items-center gap-2">
                <b>
                  {history.total} complaint{history.total === 1 ? "" : "s"}
                </b>
                {history.by_status.map(({ status, count }) => (
                  <Chip key={status} tone={STATUS_TONE[statusLabel(status)]}>
                    {statusLabel(status)} {count}
                  </Chip>
                ))}
              </div>
              <div className="flex flex-wrap gap-x-6 gap-y-1">
                <span>
                  Confirmed violations <b>{history.confirmed}</b>
                </span>
                <span>
                  Unconfirmed complaints <b>{history.unconfirmed}</b>
                </span>
                <span>
                  Most reported <b>{history.top_category ?? "–"}</b>
                </span>
                <span>
                  Latest <b>{history.latest_date ? day(history.latest_date) : "–"}</b>
                </span>
              </div>
              {history.repeated_categories.length > 0 && (
                <p className="font-bold text-amber-900">Repeated recently: {history.repeated_categories.join(", ")}</p>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}

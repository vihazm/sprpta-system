import { Icon } from "@/components/dashboard/icons";
import { formatDay } from "./query";
import type { CloseBy } from "./types";

function timeLeft({ daysLeft, overdue }: CloseBy) {
  const days = Math.abs(daysLeft);
  if (overdue) return days === 0 ? "Overdue since today" : `Overdue by ${days} ${days === 1 ? "day" : "days"}`;
  if (days === 0) return "Due today";
  return `${days} ${days === 1 ? "day" : "days"} left`;
}

/** When the case should be closed, while the work is still to be done: calm at first, amber when near, red once past. */
export function Deadline({ closeBy }: { closeBy: CloseBy }) {
  const look = closeBy.overdue ? "bg-red-50 text-red-800" : closeBy.dueSoon ? "bg-amber-50 text-amber-900" : "bg-[#f7f4f5] text-slate-ink";
  return (
    <div className={`flex items-start gap-3 rounded-[1.25rem] px-[1.15rem] py-[0.95rem] ${look}`}>
      <span className="mt-[0.1rem] flex-none">
        <Icon name={closeBy.overdue ? "warning" : "clock"} size={18} />
      </span>
      <div>
        <p className="m-0 text-[0.95rem] font-extrabold">
          {timeLeft(closeBy)} · {closeBy.overdue ? "was due" : "close by"} {formatDay(closeBy.at)}
        </p>
        <p className="m-0 mt-0.5 text-[0.78rem] leading-[1.45]">
          {closeBy.overdue
            ? "Carry it out and mark it as done as soon as you can."
            : "This includes the approval, so leave some time after your work."}
        </p>
      </div>
    </div>
  );
}

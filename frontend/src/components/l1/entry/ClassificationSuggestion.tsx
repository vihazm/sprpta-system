"use client";

import { Icon } from "@/components/dashboard/icons";
import type { Intake } from "@/components/l1/intake/api";

const PRIORITY_STYLE: Record<string, string> = {
  Critical: "bg-red-600 text-white",
  High: "bg-orange-500 text-white",
  Medium: "bg-yellow-300 text-yellow-950",
  Low: "bg-green-600 text-white",
};

// What the reading suggests for priority and category, why, and whether the officer has confirmed it. The suggestion is
// never final: it fills the fields, the officer can change both, and a Critical one is a safety flag, not a decision.
export function ClassificationSuggestion({
  intake,
  severityId,
  categoryId,
  severityName,
  categoryName,
}: {
  intake: Intake | null | undefined;
  severityId: number | null;
  categoryId: number | null;
  severityName: string;
  categoryName: string;
}) {
  const d = intake?.extracted_data;
  if (!d) return null;
  const priority = typeof d.severity_suggestion === "string" ? d.severity_suggestion : null;
  const category = typeof d.category_name === "string" ? d.category_name : null;
  if (!priority && !category) return null;

  const priorityKept = priority !== null && severityId !== null && severityName === priority;
  const categoryKept = category !== null && categoryId !== null && categoryName === category;
  const state = (suggested: string | null, kept: boolean, chosen: string) =>
    suggested === null ? "No suggestion" : kept ? "Suggested, matches your choice" : chosen ? "Changed by you" : "Suggested, please review";

  return (
    <section aria-label="Suggested priority and category" className="flex flex-col gap-2.5 rounded-[1.25rem] bg-sky-50 px-4 py-3.5 text-sky-950">
      {(d.safety_warning as unknown) === true && (
        <p role="alert" className="m-0 inline-flex items-center gap-2 rounded-xl bg-red-600 px-3 py-2 text-[0.8rem] font-extrabold text-white">
          <Icon name="warning" size={16} />
          Possible passenger safety risk. Check this complaint now and follow the authorised escalation process.
        </p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1">
          <span className="text-[0.72rem] font-bold uppercase tracking-wide">Suggested Priority</span>
          {priority ? (
            <span className={`w-fit rounded-full px-3 py-1 text-[0.8rem] font-extrabold ${PRIORITY_STYLE[priority] ?? "bg-slate-200"}`}>{priority}</span>
          ) : (
            <span className="text-[0.8rem]">None: no rule matched, choose it yourself.</span>
          )}
          <span className="text-[0.72rem]">{state(priority, priorityKept, severityName)}</span>
        </div>
        <div className="flex flex-col gap-1">
          <span className="text-[0.72rem] font-bold uppercase tracking-wide">Suggested Category</span>
          <span className="text-[0.85rem] font-extrabold">{category ?? "None: choose it yourself."}</span>
          <span className="text-[0.72rem]">{state(category, categoryKept, categoryName)}</span>
        </div>
      </div>
      {typeof d.priority_explanation === "string" && <p className="m-0 text-[0.78rem]">{d.priority_explanation}</p>}
      {typeof d.category_explanation === "string" && <p className="m-0 text-[0.78rem]">{d.category_explanation}</p>}
      <p className="m-0 text-[0.72rem]">
        A suggestion from rules and the language model, not an official decision. Check it and change it if it is wrong.
        The priority sets the time targets; it is not a finding against anyone.
      </p>
    </section>
  );
}

"use client";

import Link from "next/link";
import { useState } from "react";
import { Card, PillButton, muted } from "@/components/dashboard/ui";
import { notify } from "@/lib/notify";
import { saveCategoryTargets, type CategoryTargets } from "./api";

const th = "px-2.5 py-1 text-center text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";

// A grid of categories against targets. A target with nothing ticked allows every category.
export function CategoryTargetsPage({ initial }: { initial: CategoryTargets }) {
  const [targets, setTargets] = useState(initial.targets);
  const [busy, setBusy] = useState(false);

  function toggle(targetId: number, categoryId: number) {
    setTargets((all) =>
      all.map((t) =>
        t.id !== targetId
          ? t
          : {
              ...t,
              category_ids: t.category_ids.includes(categoryId)
                ? t.category_ids.filter((id) => id !== categoryId)
                : [...t.category_ids, categoryId],
            },
      ),
    );
  }

  async function save() {
    setBusy(true);
    const result = await saveCategoryTargets(targets);
    setBusy(false);
    if (!result.ok) return notify.error("Could not save", result.message);
    setTargets(result.data.targets);
    notify.success("Saved", "Level 1 sees the new lists on the next complaint form.");
  }

  return (
    <Card className="gap-[0.9rem]">
      <div>
        <Link href="/admin/master-data" className="focus-ring rounded text-[0.78rem] font-bold text-crimson hover:underline">
          Back to Master data
        </Link>
        <h2 className="mt-1 text-[1.25rem] font-extrabold tracking-[-0.015em]">Categories by target</h2>
        <p className={`mt-0.5 ${muted}`}>
          Tick the categories Level 1 may use against each target. A target with nothing ticked allows every category.
          Confirm the mapping with the client before relying on it.
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-y-1 text-[0.81rem]">
          <thead>
            <tr>
              <th className={`${th} !text-left`}>Category</th>
              {targets.map((t) => (
                <th key={t.id} className={th}>
                  {t.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {initial.categories.map((c) => (
              <tr key={c.id} className="*:bg-[#faf6f7] *:px-2.5 *:py-2.5 *:first:rounded-l-[1.1rem] *:last:rounded-r-[1.1rem]">
                <th scope="row" className="text-left font-bold">
                  {c.name}
                </th>
                {targets.map((t) => (
                  <td key={t.id} className="text-center">
                    <input
                      type="checkbox"
                      className="size-4 accent-crimson"
                      aria-label={`${c.name} for ${t.name}`}
                      checked={t.category_ids.includes(c.id)}
                      onChange={() => toggle(t.id, c.id)}
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {initial.categories.length === 0 && <p className={muted}>Add a category under Master data first.</p>}
      </div>
      <PillButton primary className="self-start" onClick={save} disabled={busy}>
        {busy ? "Saving…" : "Save mapping"}
      </PillButton>
    </Card>
  );
}

"use client";

import { useState } from "react";
import { Field } from "@/components/dashboard/controls";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, Chip, PillButton, eyebrow, muted } from "@/components/dashboard/ui";
import { notify } from "@/lib/notify";
import { saveRating, type Rating } from "./api";
import { NumberInput, parsed } from "./NumberInput";

// The single constants of the formula, with how each is used (System Flow Document 5.6).
const CONSTANTS = [
  { key: "penalty_multiplier", label: "Penalty multiplier", hint: "Points taken off per penalty point", step: 0.5 },
  { key: "credit_value", label: "Credit value", hint: "Points added per verified commendation", step: 0.5 },
  { key: "credit_cap", label: "Credit cap", hint: "Most commendations that count", step: 1 },
  { key: "window_months", label: "Window (months)", hint: "How far back complaints count", step: 1 },
  { key: "partial_factor", label: "Partly substantiated", hint: "Share of the weight it counts (0 to 1)", step: 0.05 },
] as const;
const BANDS = [
  { key: "excellent", label: "Excellent from" },
  { key: "good", label: "Good from" },
  { key: "needs_improvement", label: "Needs improvement from" },
] as const;

type Constant = (typeof CONSTANTS)[number]["key"];
type Band = (typeof BANDS)[number]["key"];
type Form = { weights: string[]; constants: Record<Constant, string>; bands: Record<Band, string> };

function asForm(r: Rating): Form {
  return {
    weights: r.weights.map((w) => String(w.weight)),
    constants: Object.fromEntries(CONSTANTS.map((c) => [c.key, String(r[c.key])])) as Form["constants"],
    bands: Object.fromEntries(BANDS.map((b) => [b.key, String(r.band_limits[b.key])])) as Form["bands"],
  };
}

// The staff rating constants (UI-AD-12). The rating itself is not built yet; these values are kept so it can use
// them, and every saved change raises the formula version, which each rating snapshot will carry.
export function RatingCard({ initial }: { initial: Rating }) {
  const [saved, setSaved] = useState(initial);
  const [form, setForm] = useState(() => asForm(initial));
  const [busy, setBusy] = useState(false);

  const changed = JSON.stringify(form) !== JSON.stringify(asForm(saved));

  async function save() {
    const numbers = [...form.weights, ...Object.values(form.constants), ...Object.values(form.bands)].map(parsed);
    if (numbers.some((n) => n === null)) return notify.error("Check the rating constants", "Fill in every box.");

    const value = (text: string) => parsed(text) as number;
    const rating: Rating = {
      ...saved,
      weights: saved.weights.map((w, i) => ({ ...w, weight: value(form.weights[i]) })),
      penalty_multiplier: value(form.constants.penalty_multiplier),
      credit_value: value(form.constants.credit_value),
      credit_cap: value(form.constants.credit_cap),
      window_months: value(form.constants.window_months),
      partial_factor: value(form.constants.partial_factor),
      band_limits: {
        excellent: value(form.bands.excellent),
        good: value(form.bands.good),
        needs_improvement: value(form.bands.needs_improvement),
      },
    };

    setBusy(true);
    const result = await saveRating(rating);
    setBusy(false);
    if (!result.ok) return notify.error("Could not save the rating constants", result.message);
    setSaved(result.data.rating);
    setForm(asForm(result.data.rating));
    notify.success("Rating constants saved", `They are now formula version ${result.data.rating.formula_version}.`);
  }

  return (
    <Card>
      <CardHeading
        title="Staff rating"
        subtitle="The constants of the rating formula"
        action={<Chip>Formula version {saved.formula_version}</Chip>}
      />
      <Note tone="rose">
        The staff rating is not built yet. These values are kept here and will be used once it is. Saving a change raises
        the formula version.
      </Note>

      <div className="flex flex-col gap-2">
        <p className={eyebrow}>Weight of each severity</p>
        <div className="grid grid-cols-2 gap-3 min-[640px]:grid-cols-4">
          {saved.weights.map((w, i) => (
            <Field key={w.severity_id} label={w.name} htmlFor={`weight-${w.severity_id}`}>
              <NumberInput
                id={`weight-${w.severity_id}`}
                label={`${w.name} weight`}
                value={form.weights[i]}
                step={0.5}
                max={100}
                onChange={(text) =>
                  setForm((f) => ({ ...f, weights: f.weights.map((old, j) => (j === i ? text : old)) }))
                }
              />
            </Field>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 min-[640px]:grid-cols-2 min-[1500px]:grid-cols-3">
        {CONSTANTS.map((c) => (
          <Field key={c.key} label={c.label} htmlFor={`rating-${c.key}`}>
            <NumberInput
              id={`rating-${c.key}`}
              label={c.label}
              value={form.constants[c.key]}
              step={c.step}
              max={c.key === "partial_factor" ? 1 : undefined}
              onChange={(text) => setForm((f) => ({ ...f, constants: { ...f.constants, [c.key]: text } }))}
            />
            <span className={muted}>{c.hint}</span>
          </Field>
        ))}
      </div>

      <div className="flex flex-col gap-2">
        <p className={eyebrow}>Bands (lowest score of each; below the last is Poor)</p>
        <div className="grid grid-cols-1 gap-3 min-[640px]:grid-cols-3">
          {BANDS.map((b) => (
            <Field key={b.key} label={b.label} htmlFor={`band-${b.key}`}>
              <NumberInput
                id={`band-${b.key}`}
                label={b.label}
                value={form.bands[b.key]}
                min={1}
                max={100}
                onChange={(text) => setForm((f) => ({ ...f, bands: { ...f.bands, [b.key]: text } }))}
              />
            </Field>
          ))}
        </div>
      </div>

      <p className={muted}>Score = 100 − penalty multiplier × penalty points + credit value × credits, kept between 0 and 100.</p>
      <PillButton primary className="self-start" disabled={busy || !changed} onClick={save}>
        {busy ? "Saving…" : "Save rating constants"}
      </PillButton>
    </Card>
  );
}

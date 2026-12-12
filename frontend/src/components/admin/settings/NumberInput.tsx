import { inputClass } from "@/components/dashboard/controls";

/** A small number box. The value is kept as typed, so a box can be cleared while editing; the form checks it on save. */
export function NumberInput({
  id,
  label,
  value,
  onChange,
  step = 1,
  min = 0,
  max,
}: {
  id: string;
  label: string; // read out by screen readers; the visible label is the table heading or the field above
  value: string;
  onChange: (value: string) => void;
  step?: number;
  min?: number;
  max?: number;
}) {
  return (
    <input
      id={id}
      type="number"
      inputMode="decimal"
      aria-label={label}
      className={`${inputClass} !h-10 w-full min-w-[3.25rem] !px-[0.7rem] tabular-nums`}
      value={value}
      step={step}
      min={min}
      max={max}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

/** The number in a box, or null when it is empty or not a number. */
export function parsed(value: string): number | null {
  return value.trim() === "" || Number.isNaN(Number(value)) ? null : Number(value);
}

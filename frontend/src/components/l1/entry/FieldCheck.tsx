import type { Check, FieldState } from "./field-checks";

const LOOK: Record<FieldState, { dot: string; text: string; label: string }> = {
  verified: { dot: "bg-emerald-500", text: "text-emerald-800", label: "Verified" },
  check: { dot: "bg-amber-500", text: "text-amber-900", label: "Check" },
  wrong: { dot: "bg-red-500", text: "text-red-800", label: "Wrong" },
  missing: { dot: "bg-slate-400", text: "text-muted", label: "Missing" },
};

export function FieldCheck({ check }: { check?: Check }) {
  if (!check) return null;
  const look = LOOK[check.state];

  return (
    <p className={`flex items-center gap-1.5 text-[0.75rem] leading-[1.45] ${look.text}`}>
      <span aria-hidden="true" className={`size-[0.5rem] flex-none rounded-full ${look.dot}`} />
      <span>
        <b>{look.label}.</b> {check.text}
      </span>
    </p>
  );
}

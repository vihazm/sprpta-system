"use client";

import type { FieldCheck } from "./types";

const STYLE: Record<FieldCheck["status"], { dot: string; text: string }> = {
  verified: { dot: "bg-green-600", text: "Database verified" },
  extracted: { dot: "bg-blue-600", text: "Extracted or entered" },
  review: { dot: "bg-yellow-400", text: "Manual review required" },
  invalid: { dot: "bg-red-600", text: "Invalid or conflicting" },
  missing: { dot: "bg-slate-400", text: "Not available" },
};

// One line per field: the colour and the words say how far it can be trusted, and why. There are no percentages: nothing
// here is measured, so none is shown. Red lines must be fixed before forwarding; yellow ones are for the officer to check.
export function FieldVerificationPanel({
  checks,
  checking,
  failed,
}: {
  checks: Record<string, FieldCheck> | null;
  checking: boolean;
  failed: boolean;
}) {
  const entries = checks ? Object.entries(checks) : [];
  const red = entries.filter(([, c]) => c.status === "invalid");
  const yellow = entries.filter(([, c]) => c.status === "review");

  return (
    <section aria-label="Field verification" className="flex flex-col gap-2.5 rounded-[1.25rem] bg-slate-50 px-4 py-3.5 text-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <b className="text-[0.85rem]">Final verification</b>
        {checking && <span className="animate-pulse text-[0.72rem]" role="status">Checking the records…</span>}
      </div>
      {failed && (
        <p className="m-0 text-[0.78rem] text-red-800" role="alert">
          The fields could not be checked just now. The server checks everything again before the complaint is forwarded.
        </p>
      )}
      {checks && (
        <>
          {red.length > 0 ? (
            <p className="m-0 rounded-xl bg-red-50 px-3 py-2 text-[0.78rem] font-bold text-red-900" role="alert">
              Fix before forwarding: {red.map(([, c]) => c.label).join(", ")}.
            </p>
          ) : yellow.length > 0 ? (
            <p className="m-0 rounded-xl bg-yellow-50 px-3 py-2 text-[0.78rem] text-yellow-900">
              Please check: {yellow.map(([, c]) => c.label).join(", ")}.
            </p>
          ) : (
            <p className="m-0 rounded-xl bg-green-50 px-3 py-2 text-[0.78rem] text-green-900">No validation errors or warnings.</p>
          )}
          <ul className="m-0 grid list-none gap-x-6 gap-y-1.5 p-0 sm:grid-cols-2">
            {entries.map(([key, c]) => (
              <li key={key} className="flex items-start gap-2 text-[0.76rem]">
                <span aria-hidden="true" className={`mt-1 size-2.5 shrink-0 rounded-full ${STYLE[c.status].dot}`} />
                <span>
                  <b>{c.label}</b> <span className="text-slate-600">· {STYLE[c.status].text}</span>
                  <br />
                  <span className="text-slate-700">{c.message}</span>
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

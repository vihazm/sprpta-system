import { Icon } from "@/components/dashboard/icons";
import { Card, Chip, eyebrow, muted } from "@/components/dashboard/ui";
import { formatSize, isImage } from "@/components/cp/files";
import { AddProof } from "./AddProof";
import { Deadline } from "./Deadline";
import { DownloadDocument } from "./DownloadDocument";
import { proofUrl } from "./api";
import { formatDay } from "./query";
import type { IsCase } from "./types";

export const TONE = { awaiting_implementation: "warn", done_awaiting_approval: "ok", closed: "info" } as const;

/** The three stops of a case after the officer has decided: decided, carried out on the ground, approved. */
function Steps({ c }: { c: IsCase }) {
  const carried = c.status !== "awaiting_implementation";
  const approved = c.status === "closed";
  const steps = [
    { label: "Decided by the officer", note: "The action and solution document are ready.", state: "done" },
    {
      label: "Carried out on the ground",
      note: c.done ? `Recorded by ${c.done.doneBy} · ${formatDay(c.done.carriedOutOn)}` : "Waiting for you.",
      state: carried ? "done" : "now",
    },
    {
      label: "Approved by the officer",
      note: approved ? `The case is closed${c.done?.approvedOn ? ` · ${formatDay(c.done.approvedOn)}` : ""}.` : "Then the case is closed.",
      state: approved ? "done" : carried ? "now" : "later",
    },
  ] as const;
  return (
    <ol className="m-0 list-none p-0">
      {steps.map((step, i) => (
        <li key={step.label} className="flex gap-3.5">
          <div className="flex w-[1.9rem] flex-none flex-col items-center">
            <span
              className={`grid size-[1.9rem] place-items-center rounded-full text-[0.8rem] font-extrabold ${
                step.state === "done"
                  ? "bg-emerald-700 text-white"
                  : step.state === "now"
                    ? "bg-crimson text-white shadow-[0_0_0_0.35rem_rgba(179,17,47,0.14)]"
                    : "bg-[#e5e1e3] text-slate-muted"
              }`}
            >
              {step.state === "done" ? "✓" : i + 1}
            </span>
            {i < steps.length - 1 && (
              <span className={`min-h-[1.4rem] w-[3px] flex-1 rounded-full ${step.state === "done" ? "bg-emerald-700" : "bg-[#e5e1e3]"}`} />
            )}
          </div>
          <div className="pb-3.5 pt-[0.15rem]">
            <p className="m-0 text-[0.9rem] font-extrabold">{step.label}</p>
            <p className={`m-0 ${muted}`}>{step.note}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}

/** One case (UI-IS-02): what was decided, what to do, where it stands, and the proof once it is done. */
export function CaseView({ c, onCopy, onChange }: { c: IsCase; onCopy: () => void; onChange: () => void }) {
  return (
    <>
      <Card className="!gap-5">
        <div className="flex flex-wrap items-start justify-between gap-2.5">
          <div className="min-w-0 flex-[1_1_14rem]">
            <p className={`${eyebrow} flex items-center gap-2`}>
              {c.reference}
              <button
                type="button"
                onClick={onCopy}
                aria-label="Copy the case ID"
                className="focus-ring grid size-7 cursor-pointer place-items-center rounded-full border-0 bg-field text-slate-muted transition-colors hover:text-crimson"
              >
                <Icon name="copy" size={13} />
              </button>
            </p>
            <h2 className="mt-1.5 font-display text-[1.55rem] leading-[1.2]">{c.subject ?? "No subject"}</h2>
          </div>
          <Chip tone={TONE[c.status]} large>
            {c.statusLabel}
          </Chip>
        </div>

        {c.closeBy && <Deadline closeBy={c.closeBy} />}

        <div className="rounded-[1.25rem] bg-[#fbeff2] px-[1.15rem] py-[1.05rem]">
          <p className="m-0 text-[0.69rem] font-bold uppercase tracking-[0.09em] text-[#7e0c23]">{c.done ? "Action carried out" : "Action to carry out"}</p>
          <p className="m-0 mt-1.5 font-display text-[1.4rem] leading-[1.2]">{c.action}</p>
          <p className="m-0 mt-1.5 whitespace-pre-line text-[0.9rem] leading-[1.5] text-slate-ink">{c.instruction}</p>
          {c.hasDocument && <DownloadDocument c={c} />}
        </div>

        <dl className="m-0 grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] gap-x-4 gap-y-3.5">
          {[
            ["Complaint about", c.about],
            ["Vehicle", c.vehicle],
            ["Route or stand", c.routeStand],
            ["Area", c.area],
          ].map(([label, value]) =>
            value ? (
              <div key={label}>
                <dt className={eyebrow}>{label}</dt>
                <dd className="m-0 mt-1 text-[0.95rem] font-extrabold">{value}</dd>
              </div>
            ) : null,
          )}
        </dl>
      </Card>

      <Card>
        <p className={eyebrow}>Where this case is</p>
        <Steps c={c} />
      </Card>

      {c.done && (
        <Card className="!gap-3.5">
          <p className={eyebrow}>What you recorded</p>
          <p className="m-0 text-[0.92rem] font-extrabold text-emerald-800">
            Done by {c.done.doneBy} · {formatDay(c.done.carriedOutOn)}
          </p>
          <p className="m-0 whitespace-pre-line text-[0.9rem] leading-[1.55]">{c.done.note}</p>
          {c.done.proof.length > 0 && (
            <ul className="m-0 grid list-none grid-cols-[repeat(auto-fill,minmax(8.5rem,1fr))] gap-2.5 p-0">
              {c.done.proof.map((p) => (
                <li key={p.id}>
                  <a
                    href={proofUrl(c.id, p.id)}
                    target="_blank"
                    rel="noopener"
                    aria-label={`Open ${p.fileName}`}
                    className="focus-ring flex flex-col overflow-hidden rounded-[1rem] bg-[#f7f4f5]"
                  >
                    {isImage(p.mimeType) ? (
                      // eslint-disable-next-line @next/next/no-img-element -- the staff member's own upload, served by the API
                      <img src={proofUrl(c.id, p.id)} alt={p.fileName} loading="lazy" className="aspect-[4/3] w-full object-cover" />
                    ) : (
                      <span className="grid aspect-[4/3] w-full place-items-center bg-[#fbeff2] text-crimson">
                        <Icon name="file" size={28} />
                      </span>
                    )}
                    <span className="block px-2.5 py-2">
                      <span className="block truncate text-[0.76rem] font-bold">{p.fileName}</span>
                      <span className="block text-[0.68rem] text-muted">{formatSize(p.sizeBytes)}</span>
                    </span>
                  </a>
                </li>
              ))}
            </ul>
          )}
          {c.canAddProof && <AddProof c={c} onAdded={onChange} />}
          {!c.done.approved && <p className={`m-0 ${muted}`}>Waiting for the officer to approve it. You can still add photos or receipts until then.</p>}
        </Card>
      )}
    </>
  );
}

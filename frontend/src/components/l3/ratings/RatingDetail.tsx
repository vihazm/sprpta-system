import Link from "next/link";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, Chip, PillLink, muted } from "@/components/dashboard/ui";
import { OUTCOME_LABEL, dateTime, shortDate } from "@/components/l2/format";
import type { PersonRating } from "../types";
import { AppealForm } from "./AppealForm";
import { BAND_LABEL, BAND_TONE, PERSON_TYPE_LABEL, TRIGGER_LABEL, num } from "./format";

const th = "whitespace-nowrap px-2.5 py-1 text-left text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted";

// One person's rating (UI-L3-09): the score and the sum behind it, the complaints and commendations that make it,
// and the appeals about it. Level 3 changes a rating only by resolving an appeal.
export function RatingDetail({ rating: r }: { rating: PersonRating }) {
  const f = r.formula;
  const facts = [
    { label: "Role", value: PERSON_TYPE_LABEL[r.personType] },
    { label: "Staff number", value: r.staffNumber ?? "–" },
    { label: "Counted from", value: `${shortDate(r.windowStart)} to ${shortDate(r.windowEnd)}` },
    { label: "Formula version", value: String(f.version) },
  ];

  return (
    <div className="flex max-w-[60rem] flex-col gap-4">
      <Card>
        <PillLink href="/l3/ratings" className="self-start">
          <Icon name="prev" size={12} />
          All ratings
        </PillLink>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="font-display text-[1.6rem] leading-[1.15] tracking-[-0.035em]">{r.name}</h2>
            <div className="mt-2 flex items-center gap-2.5">
              <Chip tone={BAND_TONE[r.band]} large>
                {BAND_LABEL[r.band]}
              </Chip>
              <span className={muted}>
                100 − {f.penaltyMultiplier} × {num(r.penalty)} + {f.creditValue} × {r.credits}, kept between 0 and 100
              </span>
            </div>
          </div>
          <p className="font-display text-[3.2rem] leading-none tracking-[-0.04em] tabular-nums" aria-label={`Score ${num(r.score)} out of 100`}>
            {num(r.score)}
            <span className="text-[1.1rem] text-muted"> / 100</span>
          </p>
        </div>
        <dl className="m-0 grid grid-cols-2 gap-x-4 gap-y-3 rounded-[1.25rem] bg-[#f7f4f5] p-4 sm:grid-cols-4">
          {facts.map((x) => (
            <div key={x.label}>
              <dt className="text-[0.69rem] font-bold text-muted">{x.label}</dt>
              <dd className="m-0 mt-0.5 text-[0.81rem] font-extrabold">{x.value}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <Card>
        <CardHeading
          title="Decided complaints"
          subtitle={`Substantiated complaints add their severity weight to the penalty, partly substantiated ones half of it. The last ${f.windowMonths} months.`}
        />
        {r.complaints.length === 0 ? (
          <Note>No complaint against {r.name} was decided in this period.</Note>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[34rem] border-separate border-spacing-y-1 text-[0.81rem]">
              <thead>
                <tr>
                  <th className={th}>Case</th>
                  <th className={th}>Severity</th>
                  <th className={th}>Outcome</th>
                  <th className={th}>Adds to penalty</th>
                  <th className={th}>Decided</th>
                </tr>
              </thead>
              <tbody>
                {r.complaints.map((c) => (
                  <tr key={c.caseId} className="*:bg-[#faf6f7] *:px-2.5 *:py-2.5 *:first:rounded-l-[1.1rem] *:last:rounded-r-[1.1rem]">
                    <td className="font-extrabold">{c.reference ?? "–"}</td>
                    <td>{c.severity}</td>
                    <td>{OUTCOME_LABEL[c.outcome]}</td>
                    <td className="tabular-nums">{c.weight > 0 ? num(c.weight) : "Not counted"}</td>
                    <td className="whitespace-nowrap">{shortDate(c.decidedOn)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {r.pending.length > 0 && (
          <div className="border-t border-[#f1ebed] pt-3">
            <p className="text-[0.84rem] font-extrabold">Still open, not counted yet</p>
            <p className={muted}>{r.pending.map((c) => `${c.reference ?? "No reference"} (${c.severity})`).join(", ")}</p>
          </div>
        )}
      </Card>

      <Card>
        <CardHeading
          title="Verified commendations"
          subtitle={`Each adds ${f.creditValue} to the score, up to ${f.creditCap} commendations. ${r.credits} counted.`}
        />
        {r.commendations.length === 0 ? (
          <Note>No commendation has been verified for {r.name} in this period.</Note>
        ) : (
          <ul className="m-0 flex list-none flex-col p-0">
            {r.commendations.map((c) => (
              <li key={c.id} className="flex flex-wrap justify-between gap-2 border-t border-[#f1ebed] py-2.5 first:border-t-0 first:pt-0">
                <Link href={`/l3/recommendations/${c.id}`} className="focus-ring text-[0.84rem] font-extrabold text-crimson-hover hover:underline">
                  {c.title}
                </Link>
                <span className={muted}>Verified {shortDate(c.verifiedOn)}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <CardHeading title="Appeals" subtitle="If this rating is disputed, record the appeal here and resolve it from its page." />
        {r.appeals.length === 0 && <Note>No appeal has been recorded about this person.</Note>}
        <ul className="m-0 flex list-none flex-col p-0">
          {r.appeals.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-[#f1ebed] py-2.5 first:border-t-0 first:pt-0">
              <Link href={`/l3/appeals/${a.id}`} className="focus-ring text-[0.84rem] font-extrabold text-crimson-hover hover:underline">
                {a.reference ?? "About the rating"} · {a.reason.length > 70 ? `${a.reason.slice(0, 70)}…` : a.reason}
              </Link>
              <Chip tone={a.status === "open" ? "warn" : "ok"}>{a.status === "open" ? "Open" : "Resolved"}</Chip>
            </li>
          ))}
        </ul>
        <AppealForm personId={r.personId} complaints={r.complaints} />
      </Card>

      <Card>
        <CardHeading title="How the rating changed" subtitle="A record is stored whenever a decision, a commendation, an appeal or a moved complaint changes it." />
        {r.history.length === 0 && <Note>Nothing has changed this rating yet.</Note>}
        <ul className="m-0 flex list-none flex-col p-0">
          {r.history.map((h) => (
            <li key={h.computedAt} className="flex flex-wrap justify-between gap-2 border-t border-[#f1ebed] py-2.5 first:border-t-0 first:pt-0">
              <span className="text-[0.84rem] font-extrabold">
                {num(h.score)} · {BAND_LABEL[h.band]}
                <span className="font-bold text-slate-700"> · {TRIGGER_LABEL[h.trigger] ?? h.trigger}</span>
              </span>
              <span className={muted}>
                {dateTime(h.computedAt)} · formula {h.version}
              </span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

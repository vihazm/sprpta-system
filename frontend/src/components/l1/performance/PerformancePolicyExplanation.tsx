import { Card, CardHeading, muted } from "@/components/dashboard/ui";
import { BAND_LABEL, day } from "./format";
import type { PerformancePolicy, PerformanceBand } from "./types";

const ORDER: PerformanceBand[] = ["excellent", "good", "satisfactory", "needs_improvement", "critical"];

// How the score is worked out, in plain words, with the limits of what it can tell. Read from the active policy.
export function PerformancePolicyExplanation({ policy }: { policy: PerformancePolicy | undefined }) {
  if (!policy) return null;
  const limits = policy.bandLimits;
  const from = (b: PerformanceBand, i: number) => {
    const low = b === "critical" ? 0 : limits[b];
    const high = i === 0 ? 100 : limits[ORDER[i - 1]] - 1;
    return `${low}–${high}`;
  };
  return (
    <Card>
      <CardHeading
        title="How the score works"
        subtitle={`Policy version ${policy.version}, counted from ${day(policy.periodStart)}. ${policy.isDemonstration ? "These are demonstration rules, not an official SPRPTA policy." : ""}`}
      />
      <ul className="m-0 flex list-none flex-col gap-1.5 p-0 text-[0.84rem] text-[#202631]">
        <li>Everyone starts at {policy.baseScore}. Points are taken off only for a confirmed violation with an approved action, against a verified registered person.</li>
        <li>A complaint that is received, under investigation, withdrawn, dismissed or not substantiated takes off nothing.</li>
        <li>If a decision is corrected or overturned, the earlier deduction is reversed in the history and the score is worked out again.</li>
        <li>When the person is not yet verified, the outcome is kept and the points wait as “pending attribution”.</li>
      </ul>
      <div className="grid grid-cols-1 gap-4 min-[760px]:grid-cols-2">
        <div>
          <p className="mb-1.5 text-[0.78rem] font-bold text-[#202631]">Points by approved action</p>
          <table className="w-full text-[0.82rem]">
            <tbody>
              {policy.rules.map((r) => (
                <tr key={r.code} className="border-b border-[#F0F1F4] last:border-0">
                  <td className="py-1.5 pr-3">{r.label}</td>
                  <td className="py-1.5 text-right font-bold tabular-nums">{r.points === 0 ? "0" : `−${r.points}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div>
          <p className="mb-1.5 text-[0.78rem] font-bold text-[#202631]">Performance levels</p>
          <table className="w-full text-[0.82rem]">
            <tbody>
              {ORDER.map((b, i) => (
                <tr key={b} className="border-b border-[#F0F1F4] last:border-0">
                  <td className="py-1.5 pr-3">{BAND_LABEL[b]}</td>
                  <td className="py-1.5 text-right font-bold tabular-nums">{from(b, i)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <p className={`${muted} rounded-[0.9rem] bg-[#F6F7F9] p-3`}>
        Limits: the score reflects confirmed complaint outcomes only. It is a complaint-based indicator, not a measure of
        overall conduct, and no trip or exposure data is held, so someone who works more trips can have more complaints.
        It is one input for officers, not a ranking contest and not a decision on its own.
      </p>
    </Card>
  );
}

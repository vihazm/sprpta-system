import { muted } from "@/components/dashboard/ui";
import { day } from "./format";
import type { PerformanceBand } from "./types";

// The score after each counted change, oldest first, drawn from the ledger. Shown only when there is enough to
// draw: a line through one or two points says nothing. Reversals bring the line back up.
export function PerformanceHistoryChart({ points, available, base = 100 }: { points: { at: string; score: number }[]; available: boolean; base?: number; band?: PerformanceBand }) {
  if (!available) {
    return <p className={`${muted} rounded-[0.9rem] bg-[#F6F7F9] p-3`}>There is not enough history yet to draw a chart. It appears once a few changes have been recorded.</p>;
  }
  const w = 560;
  const h = 150;
  const pad = { l: 34, r: 12, t: 10, b: 22 };
  const lows = Math.min(...points.map((p) => p.score));
  const lo = Math.max(0, Math.floor((Math.min(lows, 60) - 5) / 10) * 10);
  const x = (i: number) => pad.l + (i / (points.length - 1)) * (w - pad.l - pad.r);
  const y = (s: number) => pad.t + (1 - (s - lo) / (base - lo)) * (h - pad.t - pad.b);
  // A step line: the score holds until the next change.
  const path = points.map((p, i) => (i === 0 ? `M${x(0)},${y(p.score)}` : `H${x(i)}V${y(p.score)}`)).join("");
  const label = `Score history from ${points[0].score} to ${points[points.length - 1].score} over ${points.length - 1} changes`;
  const ticks = [lo, Math.round((lo + base) / 2), base];
  return (
    <figure className="m-0">
      <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={label} className="h-auto w-full">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={w - pad.r} y1={y(t)} y2={y(t)} stroke="#E9ECF0" />
            <text x={pad.l - 6} y={y(t) + 3} textAnchor="end" fontSize="9" fill="#6b7280">{t}</text>
          </g>
        ))}
        <path d={path} fill="none" stroke="#A50922" strokeWidth="2" strokeLinejoin="round" />
        {points.map((p, i) => (
          <circle key={i} cx={x(i)} cy={y(p.score)} r="3" fill="#FFFFFF" stroke="#790017" strokeWidth="1.5">
            <title>{`${day(p.at)}: ${p.score}`}</title>
          </circle>
        ))}
        <text x={pad.l} y={h - 6} fontSize="9" fill="#6b7280">{day(points[0].at)}</text>
        <text x={w - pad.r} y={h - 6} textAnchor="end" fontSize="9" fill="#6b7280">{day(points[points.length - 1].at)}</text>
      </svg>
      <figcaption className="sr-only">{label}</figcaption>
    </figure>
  );
}

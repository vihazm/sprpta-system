import { BAND_LABEL, BAND_STYLE } from "./format";
import type { PerformanceBand } from "./types";

// "92 / 100" with a bar and the level in words. The bar is a figure, not a progress target.
export function PerformanceScoreBar({ score, band, compact = false, showValue = true, showLevel = true }: { score: number; band: PerformanceBand; compact?: boolean; showValue?: boolean; showLevel?: boolean }) {
  return (
    <div className={`flex flex-col gap-1 ${compact ? "min-w-[7rem]" : "min-w-[9rem]"}`}>
      {showValue && (
        <p className="m-0 text-[0.86rem] font-extrabold tabular-nums text-[#202631]">
          {score} <span className="font-semibold text-muted">/ 100</span>
        </p>
      )}
      <div
        role="meter"
        aria-label={`Score ${score} out of 100, ${BAND_LABEL[band]}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={score}
        className="h-1.5 w-full overflow-hidden rounded-full bg-[#E9ECF0]"
      >
        <div className={`h-full rounded-full ${BAND_STYLE[band].bar}`} style={{ width: `${Math.max(0, Math.min(100, score))}%` }} />
      </div>
      {showLevel && <p className="m-0 text-[0.69rem] font-bold text-muted">{BAND_LABEL[band]}</p>}
    </div>
  );
}

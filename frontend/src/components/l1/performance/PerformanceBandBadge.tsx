import { BAND_LABEL, BAND_STYLE } from "./format";
import type { PerformanceBand } from "./types";

// The performance level as words as well as colour, so it reads the same without colour vision.
export function PerformanceBandBadge({ band, large = false }: { band: PerformanceBand; large?: boolean }) {
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full px-[0.7rem] py-[0.25rem] font-bold ${large ? "text-[0.8rem]" : "text-[0.72rem]"} ${BAND_STYLE[band].chip}`}
    >
      {BAND_LABEL[band]}
    </span>
  );
}

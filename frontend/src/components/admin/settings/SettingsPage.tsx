import { Card, muted } from "@/components/dashboard/ui";
import { loadSettings } from "./api";
import { RatingCard } from "./RatingCard";
import { TimeTargetsCard } from "./TimeTargetsCard";

// The Settings screen (UI-AD-12): the time targets on the left, the staff rating constants on the right. Categories
// are edited under Master data.
export async function SettingsPage() {
  const result = await loadSettings();
  if (!result.ok) {
    return (
      <Card>
        <h2 className="text-[1.06rem] font-extrabold">The settings could not be loaded</h2>
        <p className={muted}>{result.message}</p>
      </Card>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 className="text-[1.25rem] font-extrabold tracking-[-0.015em]">Settings</h2>
        <p className={`mt-0.5 ${muted}`}>
          Time targets and the staff rating constants. The values shown first are the proposed defaults of the System Flow
          Document; the client has not confirmed them yet.
        </p>
      </div>
      <div className="grid grid-cols-1 items-start gap-4 min-[1200px]:grid-cols-12">
        <div className="min-w-0 min-[1200px]:col-span-5">
          <TimeTargetsCard initial={result.data.time_targets} />
        </div>
        <div className="min-w-0 min-[1200px]:col-span-7">
          <RatingCard initial={result.data.rating} />
        </div>
      </div>
    </div>
  );
}

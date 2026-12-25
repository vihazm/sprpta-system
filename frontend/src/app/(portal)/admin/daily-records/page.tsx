import type { Metadata } from "next";
import { Suspense } from "react";
import { loadTrips } from "@/components/admin/daily-records/api";
import { DailyRecords } from "@/components/admin/daily-records/DailyRecords";
import { UsageLogsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";
import { WelcomePanel } from "@/components/portal/WelcomePanel";

export const metadata: Metadata = { title: "Daily bus records | SPRPTA" };

// The records waiting for approval are read here, while the page is built.
async function Records() {
  const first = await loadTrips("draft", "");
  return <DailyRecords initial={first.ok ? first.data : undefined} />;
}

export default function Page() {
  return (
    <WelcomePanel screen="Daily bus records">
      <Suspense fallback={<UsageLogsSkeleton />}>
        <Reveal>
          <Records />
        </Reveal>
      </Suspense>
    </WelcomePanel>
  );
}

import type { Metadata } from "next";
import { Suspense } from "react";
import { Note } from "@/components/dashboard/Note";
import { Reports } from "@/components/l3/reports/Reports";
import { loadOptions } from "@/components/l3/reports/api";
import { StatisticsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Reports | SPRPTA" };

async function ReportsPage() {
  const options = await loadOptions();
  if (!options.ok) return <Note tone="alert">{options.message}</Note>;
  return <Reports options={options.data} />;
}

export default function Page() {
  return (
    <Suspense fallback={<StatisticsSkeleton />}>
      <Reveal>
        <ReportsPage />
      </Reveal>
    </Suspense>
  );
}

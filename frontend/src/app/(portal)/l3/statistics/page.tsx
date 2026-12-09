import type { Metadata } from "next";
import { Suspense } from "react";
import { L3_STATISTICS } from "@/components/admin/statistics/api";
import { StatisticsPage } from "@/components/admin/statistics/StatisticsPage";
import { StatisticsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Statistics | SPRPTA" };

export default function Page() {
  return (
    <Suspense fallback={<StatisticsSkeleton />}>
      <Reveal>
        <StatisticsPage endpoint={L3_STATISTICS} />
      </Reveal>
    </Suspense>
  );
}

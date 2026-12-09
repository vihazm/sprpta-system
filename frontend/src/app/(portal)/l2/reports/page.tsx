import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { loadAreaReport } from "@/components/l2/api";
import { isDay, presets, todayLocal } from "@/components/l2/reports/periods";
import { ReportsPage } from "@/components/l2/reports/ReportsPage";
import { ReportsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Reports | SPRPTA" };

// The period is in the address (/l2/reports?from=2026-11-01&to=2026-11-30), which is read here inside Suspense:
// reading it outside would stop the production build. Without a period the page shows this month so far.
async function Reports({ searchParams }: { searchParams: PageProps<"/l2/reports">["searchParams"] }) {
  const { from: rawFrom, to: rawTo } = await searchParams;
  await connection(); // today's date is only known at request time
  const today = todayLocal(new Date());
  const [thisMonth] = presets(today);
  const from = typeof rawFrom === "string" && isDay(rawFrom) ? rawFrom : thisMonth.from;
  const to = typeof rawTo === "string" && isDay(rawTo) ? rawTo : thisMonth.to;
  const result = await loadAreaReport(from, to);
  return <ReportsPage key={`${from}|${to}`} today={today} from={from} to={to} report={result.ok ? result.data : undefined} error={result.ok ? undefined : result.message} />;
}

export default function Page({ searchParams }: PageProps<"/l2/reports">) {
  return (
    <Suspense fallback={<ReportsSkeleton />}>
      <Reveal>
        <Reports searchParams={searchParams} />
      </Reveal>
    </Suspense>
  );
}

import type { Metadata } from "next";
import { Suspense } from "react";
import { Note } from "@/components/dashboard/Note";
import { DEFAULT_QUERY, loadLeaderboard, loadOverview } from "@/components/l1/performance/api";
import { PerformanceLeaderboardPage } from "@/components/l1/performance/PerformanceLeaderboardPage";
import { CasesSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Performance Leaderboard | SPRPTA" };

// The cards and the first page of the drivers' list are read together while the page is built.
async function Leaderboard({ searchParams }: { searchParams: Promise<{ role?: string }> }) {
  const role = (await searchParams).role === "conductor" ? "conductor" : "driver";
  const [overview, first] = await Promise.all([loadOverview(), loadLeaderboard({ ...DEFAULT_QUERY, role })]);
  if (!overview.ok && !first.ok) return <Note tone="alert">{overview.message}</Note>;
  return <PerformanceLeaderboardPage role={role} overview={overview.ok ? overview.data : undefined} initial={first.ok ? first.data : undefined} />;
}

export default function Page({ searchParams }: { searchParams: Promise<{ role?: string }> }) {
  return (
    <div className="flex flex-col gap-4">
      <header className="rounded-[1.6rem] bg-white px-[2rem] py-[1.6rem] shadow-[0_1px_2px_rgba(60,20,30,0.05),0_24px_48px_-30px_rgba(110,8,30,0.28),0_0_0_1px_rgba(60,20,30,0.04)]">
        <h1 className="m-0 font-display text-[1.7rem] leading-[1.15] tracking-[-0.035em] text-[#202631]">Performance Leaderboard</h1>
        <p className="mb-0 mt-1 text-[0.9rem] text-muted">View driver and conductor scores based on confirmed official complaint outcomes.</p>
      </header>
      <Suspense fallback={<CasesSkeleton />}>
        <Reveal>
          <Leaderboard searchParams={searchParams} />
        </Reveal>
      </Suspense>
    </div>
  );
}

import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { Note } from "@/components/dashboard/Note";
import { loadPerson } from "@/components/l1/performance/api";
import { PersonnelPerformanceDetails } from "@/components/l1/performance/PersonnelPerformanceDetails";
import { RecommendationSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Performance Details | SPRPTA" };

async function Person({ params }: { params: PageProps<"/l1/leaderboard/[personId]">["params"] }) {
  const id = Number((await params).personId);
  if (!Number.isSafeInteger(id) || id < 1) notFound();
  const result = await loadPerson(id);
  if (!result.ok) {
    if (result.status === 404) notFound();
    return <Note tone="alert">{result.message}</Note>;
  }
  return <PersonnelPerformanceDetails person={result.data} />;
}

export default function Page({ params }: PageProps<"/l1/leaderboard/[personId]">) {
  return (
    <Suspense fallback={<RecommendationSkeleton />}>
      <Reveal>
        <Person params={params} />
      </Reveal>
    </Suspense>
  );
}

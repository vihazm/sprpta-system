import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { Note } from "@/components/dashboard/Note";
import { AppealDetail } from "@/components/l3/appeals/AppealDetail";
import { loadAppeal } from "@/components/l3/appeals/api";
import { RecommendationSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Appeal | SPRPTA" };

async function Appeal({ params }: { params: PageProps<"/l3/appeals/[id]">["params"] }) {
  const id = Number((await params).id);
  if (!Number.isSafeInteger(id) || id < 1) notFound();
  const result = await loadAppeal(id);
  if (!result.ok) {
    if (result.status === 404) notFound();
    return <Note tone="alert">{result.message}</Note>;
  }
  return <AppealDetail initial={result.data} />;
}

export default function Page({ params }: PageProps<"/l3/appeals/[id]">) {
  return (
    <Suspense fallback={<RecommendationSkeleton />}>
      <Reveal>
        <Appeal params={params} />
      </Reveal>
    </Suspense>
  );
}

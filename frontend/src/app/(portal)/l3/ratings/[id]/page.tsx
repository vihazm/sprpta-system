import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { Note } from "@/components/dashboard/Note";
import { loadPersonRating } from "@/components/l3/ratings/api";
import { RatingDetail } from "@/components/l3/ratings/RatingDetail";
import { RecommendationSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Rating | SPRPTA" };

async function Rating({ params }: { params: PageProps<"/l3/ratings/[id]">["params"] }) {
  const id = Number((await params).id);
  if (!Number.isSafeInteger(id) || id < 1) notFound();
  const result = await loadPersonRating(id);
  if (!result.ok) {
    if (result.status === 404) notFound();
    return <Note tone="alert">{result.message}</Note>;
  }
  return <RatingDetail rating={result.data} />;
}

export default function Page({ params }: PageProps<"/l3/ratings/[id]">) {
  return (
    <Suspense fallback={<RecommendationSkeleton />}>
      <Reveal>
        <Rating params={params} />
      </Reveal>
    </Suspense>
  );
}

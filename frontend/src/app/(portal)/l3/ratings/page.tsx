import type { Metadata } from "next";
import { Suspense } from "react";
import { Note } from "@/components/dashboard/Note";
import { loadRatings } from "@/components/l3/ratings/api";
import { RatingsList } from "@/components/l3/ratings/RatingsList";
import { CasesSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Ratings | SPRPTA" };

async function Ratings() {
  const first = await loadRatings({ search: "", personType: "", band: "", page: 1 });
  if (!first.ok) return <Note tone="alert">{first.message}</Note>;
  return <RatingsList initial={first.data} />;
}

export default function Page() {
  return (
    <Suspense fallback={<CasesSkeleton />}>
      <Reveal>
        <Ratings />
      </Reveal>
    </Suspense>
  );
}

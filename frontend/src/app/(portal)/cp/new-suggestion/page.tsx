import type { Metadata } from "next";
import { Suspense } from "react";
import { NewSuggestionForm } from "@/components/cp/NewSuggestionForm";
import { CpFormSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "New suggestion | SPRPTA" };

type Params = Promise<{ kind?: string }>;

// ?kind=commendation opens the form ready to praise someone (a link from the dashboard). It is read inside Suspense,
// so the rest of the page can still be prerendered.
async function Form({ searchParams }: { searchParams: Params }) {
  const { kind } = await searchParams;
  return <NewSuggestionForm initialKind={kind === "commendation" ? "commendation" : "improvement"} />;
}

export default function Page({ searchParams }: { searchParams: Params }) {
  return (
    <Suspense fallback={<CpFormSkeleton />}>
      <Reveal>
        <Form searchParams={searchParams} />
      </Reveal>
    </Suspense>
  );
}

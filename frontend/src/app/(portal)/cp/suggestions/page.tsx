import type { Metadata } from "next";
import { Suspense } from "react";
import { loadSuggestions } from "@/components/cp/api";
import { MySuggestions } from "@/components/cp/MySuggestions";
import { Card } from "@/components/dashboard/ui";
import { CpComplaintsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "My suggestions | SPRPTA" };

// The suggestions are read here, while the page is built. ?id= opens one of them (a link from the dashboard).
async function Suggestions({ searchParams }: { searchParams: Promise<{ id?: string }> }) {
  const [result, { id }] = await Promise.all([loadSuggestions(), searchParams]);
  if (!result.ok) {
    return (
      <Card>
        <p className="text-[0.9rem] font-bold text-error">Your suggestions could not be loaded.</p>
        <p className="text-[0.78rem] text-muted">{result.message}</p>
      </Card>
    );
  }
  const selected = Number(id);
  return <MySuggestions suggestions={result.data} selectedId={Number.isInteger(selected) ? selected : null} />;
}

export default function Page({ searchParams }: { searchParams: Promise<{ id?: string }> }) {
  return (
    <Suspense fallback={<CpComplaintsSkeleton />}>
      <Reveal>
        <Suggestions searchParams={searchParams} />
      </Reveal>
    </Suspense>
  );
}

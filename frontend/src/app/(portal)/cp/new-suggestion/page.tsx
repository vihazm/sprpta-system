import type { Metadata } from "next";
import { NewSuggestionForm } from "@/components/cp/NewSuggestionForm";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "New suggestion | SPRPTA" };

// ?kind=commendation opens the form ready to praise someone (a link from the dashboard).
export default async function Page({ searchParams }: { searchParams: Promise<{ kind?: string }> }) {
  const { kind } = await searchParams;
  return (
    <Reveal>
      <NewSuggestionForm initialKind={kind === "commendation" ? "commendation" : "improvement"} />
    </Reveal>
  );
}

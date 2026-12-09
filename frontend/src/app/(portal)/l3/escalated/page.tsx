import type { Metadata } from "next";
import { Suspense } from "react";
import { CasesSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";
import { listEscalated } from "@/components/l3/api";
import { EscalatedCases } from "@/components/l3/escalated/EscalatedCases";
import type { EscalatedView } from "@/components/l3/types";

export const metadata: Metadata = { title: "Escalated cases | SPRPTA" };

const VIEWS: string[] = ["waiting", "decided", "overdue"];

// The first view of the list is read here, while the page is built, using the view in the address.
async function Escalated({ searchParams }: { searchParams: PageProps<"/l3/escalated">["searchParams"] }) {
  const { view: raw } = await searchParams;
  const view = typeof raw === "string" && VIEWS.includes(raw) ? (raw as EscalatedView) : null;
  const first = await listEscalated({ view, severity: null, search: "", page: 1 });
  return <EscalatedCases view={view} initial={first.ok ? first.data : undefined} />;
}

export default function Page({ searchParams }: PageProps<"/l3/escalated">) {
  return (
    <Suspense fallback={<CasesSkeleton />}>
      <Reveal>
        <Escalated searchParams={searchParams} />
      </Reveal>
    </Suspense>
  );
}

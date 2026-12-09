import type { Metadata } from "next";
import { Suspense } from "react";
import { Note } from "@/components/dashboard/Note";
import { AppealsList } from "@/components/l3/appeals/AppealsList";
import { loadAppeals } from "@/components/l3/appeals/api";
import { CasesSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Appeals | SPRPTA" };

async function Appeals() {
  const first = await loadAppeals("open");
  if (!first.ok) return <Note tone="alert">{first.message}</Note>;
  return <AppealsList initial={first.data} />;
}

export default function Page() {
  return (
    <Suspense fallback={<CasesSkeleton />}>
      <Reveal>
        <Appeals />
      </Reveal>
    </Suspense>
  );
}

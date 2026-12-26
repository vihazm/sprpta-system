import type { Metadata } from "next";
import { Suspense } from "react";
import { listHandled, loadCase } from "@/components/is/api";
import { MyWork } from "@/components/is/MyWork";
import { FIRST_VIEW } from "@/components/is/handled";
import { Card } from "@/components/dashboard/ui";
import { MyWorkSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "My Work | SPRPTA" };

type Params = Promise<{ id?: string }>;

// The first list and the open case are read here, while the page is built. ?id= opens one case; without it the
// newest one is shown beside the list.
async function Work({ searchParams }: { searchParams: Params }) {
  const [first, { id }] = await Promise.all([listHandled(FIRST_VIEW), searchParams]);
  if (!first.ok) {
    return (
      <Card>
        <p className="text-[0.9rem] font-bold text-error">Your cases could not be loaded.</p>
        <p className="text-[0.78rem] text-muted">{first.message}</p>
      </Card>
    );
  }
  const asked = Number.isSafeInteger(Number(id)) && Number(id) > 0 ? Number(id) : null;
  const found = asked ? await loadCase(asked) : null;
  // Only finished work belongs here: a case still waiting to be carried out opens in Case search.
  const linked = found?.ok && found.data.done ? found.data : null;
  const newest = !linked && first.data.items[0] ? await loadCase(first.data.items[0].id) : null;
  return <MyWork initial={first.data} initialCase={linked ?? (newest?.ok ? newest.data : null)} opened={!!linked} />;
}

export default function Page({ searchParams }: { searchParams: Params }) {
  return (
    <Suspense fallback={<MyWorkSkeleton />}>
      <Reveal>
        <Work searchParams={searchParams} />
      </Reveal>
    </Suspense>
  );
}

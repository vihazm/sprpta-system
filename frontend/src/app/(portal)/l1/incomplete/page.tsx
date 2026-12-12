import type { Metadata } from "next";
import { Suspense } from "react";
import { listComplaints } from "@/components/l1/dashboard/api";
import { IncompletePage } from "@/components/l1/complaints/IncompletePage";
import { ComplaintsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";
import { L1Page } from "@/components/l1/L1Page";

export const metadata: Metadata = { title: "Incomplete Cases | SPRPTA" };

async function List() {
  const first = await listComplaints({ status: "incomplete", target: null, scope: "mine", search: "", page: 1 });
  return <IncompletePage initial={first.ok ? first.data : undefined} />;
}

export default function Page() {
  return (
    <L1Page title="Incomplete Cases">
      <Suspense fallback={<ComplaintsSkeleton />}>
        <Reveal>
          <List />
        </Reveal>
      </Suspense>
    </L1Page>
  );
}

import type { Metadata } from "next";
import { Suspense } from "react";
import { listComplaints } from "@/components/l1/dashboard/api";
import { DraftsPage } from "@/components/l1/complaints/DraftsPage";
import { ComplaintsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";
import { L1Page } from "@/components/l1/L1Page";

export const metadata: Metadata = { title: "Draft Complaints | SPRPTA" };

async function List() {
  const first = await listComplaints({ status: "draft", target: null, scope: "mine", search: "", page: 1 });
  return <DraftsPage initial={first.ok ? first.data : undefined} />;
}

export default function Page() {
  return (
    <L1Page title="Draft Complaints">
      <Suspense fallback={<ComplaintsSkeleton />}>
        <Reveal>
          <List />
        </Reveal>
      </Suspense>
    </L1Page>
  );
}

import type { Metadata } from "next";
import { Suspense } from "react";
import { loadWorkload } from "@/components/l2/api";
import { WorkloadPage } from "@/components/l2/workload/WorkloadPage";
import { WorkloadSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Workload | SPRPTA" };

// The first view is read here, while the page is built; the severity filter then asks again from the browser.
async function Workload() {
  const first = await loadWorkload(null);
  return <WorkloadPage initial={first.ok ? first.data : undefined} />;
}

export default function Page() {
  return (
    <Suspense fallback={<WorkloadSkeleton />}>
      <Reveal>
        <Workload />
      </Reveal>
    </Suspense>
  );
}

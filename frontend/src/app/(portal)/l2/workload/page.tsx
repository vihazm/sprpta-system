import type { Metadata } from "next";
import { Suspense } from "react";
import { Card, CardHeading } from "@/components/dashboard/ui";
import { WorkloadSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Workload | SPRPTA" };

export default function Page() {
  return (
    <Suspense fallback={<WorkloadSkeleton />}>
      <Reveal>
        <Card>
          <CardHeading title="Workload" subtitle="Your cases by deadline: what to deal with first." />
          <p className="text-[0.86rem] text-muted">Soon: this page will group your cases by how many days are left.</p>
        </Card>
      </Reveal>
    </Suspense>
  );
}

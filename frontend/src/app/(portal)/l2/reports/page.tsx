import type { Metadata } from "next";
import { Suspense } from "react";
import { Card, CardHeading } from "@/components/dashboard/ui";
import { ReportsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Reports | SPRPTA" };

export default function Page() {
  return (
    <Suspense fallback={<ReportsSkeleton />}>
      <Reveal>
        <Card>
          <CardHeading title="Reports" subtitle="Your area's figures for a chosen period." />
          <p className="text-[0.86rem] text-muted">Soon: this page will summarise your area for a period and let you download it.</p>
        </Card>
      </Reveal>
    </Suspense>
  );
}

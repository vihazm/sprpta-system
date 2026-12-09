import type { Metadata } from "next";
import { Suspense } from "react";
import { Card, CardHeading } from "@/components/dashboard/ui";
import { WatchlistSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Watchlist | SPRPTA" };

export default function Page() {
  return (
    <Suspense fallback={<WatchlistSkeleton />}>
      <Reveal>
        <Card>
          <CardHeading title="Watchlist" subtitle="Buses and operators with repeated complaints." />
          <p className="text-[0.86rem] text-muted">Soon: this page will list buses and operators with repeated complaints.</p>
        </Card>
      </Reveal>
    </Suspense>
  );
}

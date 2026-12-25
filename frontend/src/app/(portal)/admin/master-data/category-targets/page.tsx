import type { Metadata } from "next";
import { Suspense } from "react";
import { loadCategoryTargets } from "@/components/admin/category-targets/api";
import { CategoryTargetsPage } from "@/components/admin/category-targets/CategoryTargetsPage";
import { UsageLogsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";
import { WelcomePanel } from "@/components/portal/WelcomePanel";
import { Card, muted } from "@/components/dashboard/ui";

export const metadata: Metadata = { title: "Categories by target | SPRPTA" };

async function Mapping() {
  const result = await loadCategoryTargets();
  if (!result.ok) {
    return (
      <Card>
        <p className={muted}>{result.message}</p>
      </Card>
    );
  }
  return <CategoryTargetsPage initial={result.data} />;
}

export default function Page() {
  return (
    <WelcomePanel screen="Master data">
      <Suspense fallback={<UsageLogsSkeleton />}>
        <Reveal>
          <Mapping />
        </Reveal>
      </Suspense>
    </WelcomePanel>
  );
}

import type { Metadata } from "next";
import { Suspense } from "react";
import { loadUsage } from "@/components/admin/usage-logs/api";
import { UsageLogs } from "@/components/admin/usage-logs/UsageLogs";
import { UsageLogsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";
import { WelcomePanel } from "@/components/portal/WelcomePanel";

export const metadata: Metadata = { title: "Usage logs | SPRPTA" };

// The first page of the logs is read here, while the page is built.
async function Logs() {
  const first = await loadUsage();
  return <UsageLogs initial={first.ok ? first.data : undefined} />;
}

export default function Page() {
  return (
    <WelcomePanel screen="Usage logs">
      <Suspense fallback={<UsageLogsSkeleton />}>
        <Reveal>
          <Logs />
        </Reveal>
      </Suspense>
    </WelcomePanel>
  );
}

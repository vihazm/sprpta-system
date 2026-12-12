import type { Metadata } from "next";
import { Suspense } from "react";
import { AuditTrail } from "@/components/l3/audit/AuditTrail";
import { loadAudit } from "@/components/l3/audit/api";
import { CasesSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Audit trail | SPRPTA" };

async function Audit() {
  const first = await loadAudit({ userId: "", caseRef: "", action: "", from: "", to: "", page: 1 });
  return <AuditTrail initial={first.ok ? first.data : undefined} />;
}

export default function Page() {
  return (
    <Suspense fallback={<CasesSkeleton />}>
      <Reveal>
        <Audit />
      </Reveal>
    </Suspense>
  );
}

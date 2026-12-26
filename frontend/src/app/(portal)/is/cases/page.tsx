import type { Metadata } from "next";
import { Suspense } from "react";
import { searchCase } from "@/components/is/api";
import { CaseSearch } from "@/components/is/CaseSearch";
import { caseIdFrom } from "@/components/is/query";
import { ComplaintsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";
import { requireRole } from "@/lib/session";

export const metadata: Metadata = { title: "Case search | SPRPTA" };

// The ground staff's home. A link such as /is/cases?id=SPRPTA-2026-000123 (the QR code on the solution document)
// opens that case straight away, after the sign-in page when needed.
async function Search({ searchParams }: { searchParams: Promise<{ id?: string }> }) {
  const [user, { id: asked }] = await Promise.all([requireRole("implementing_staff"), searchParams]);
  const id = caseIdFrom(asked ?? "");
  const found = id ? await searchCase(id) : null;
  return (
    <CaseSearch
      userId={user.id}
      initial={found?.ok ? found.data : null}
      initialQuery={id}
      initialError={found && !found.ok ? (found.status === 404 ? `No case was found for “${id}”. Check the case ID on the document.` : found.message) : ""}
    />
  );
}

export default function Page({ searchParams }: { searchParams: Promise<{ id?: string }> }) {
  return (
    <Suspense fallback={<ComplaintsSkeleton />}>
      <Reveal>
        <Search searchParams={searchParams} />
      </Reveal>
    </Suspense>
  );
}

import type { Metadata } from "next";
import { Suspense } from "react";
import { ComplaintDetails, loadComplaintDetails } from "@/components/l1/complaints/ComplaintDetails";
import { ComplaintsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";
import { WelcomePanel } from "@/components/portal/WelcomePanel";

export const metadata: Metadata = { title: "Complaint details | SPRPTA" };

async function Details({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const result = /^[1-9]\d{0,15}$/.test(id) ? await loadComplaintDetails(Number(id)) : null;
  return <ComplaintDetails complaint={result?.ok ? result.data : undefined} />;
}

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <WelcomePanel screen="Complaint details">
      <Suspense fallback={<ComplaintsSkeleton />}>
        <Reveal>
          <Details params={params} />
        </Reveal>
      </Suspense>
    </WelcomePanel>
  );
}

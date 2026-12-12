import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { ComplaintDetails } from "@/components/l1/complaints/ComplaintDetails";
import { loadComplaint, loadOptions } from "@/components/l1/entry/api";
import { ComplaintsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "Complaint details | SPRPTA" };

async function Details({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[1-9]\d{0,15}$/.test(id)) notFound();
  const [complaint, options] = await Promise.all([loadComplaint(Number(id)), loadOptions()]);
  // 404 covers both "no such complaint" and "not yours to see", so the page does not reveal which.
  if (!complaint.ok) {
    if (complaint.status === 404 || complaint.status === 403) notFound();
    throw new Error(complaint.message);
  }
  return <ComplaintDetails complaint={complaint.data} options={options.ok ? options.data : undefined} />;
}

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<ComplaintsSkeleton />}>
      <Reveal>
        <Details params={params} />
      </Reveal>
    </Suspense>
  );
}

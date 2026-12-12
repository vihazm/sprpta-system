import type { Metadata } from "next";
import { Suspense } from "react";
import { loadComplaints, loadSuggestions } from "@/components/cp/api";
import { MyActivity, type ActivityTab } from "@/components/cp/MyActivity";
import { Card } from "@/components/dashboard/ui";
import { CpComplaintsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";

export const metadata: Metadata = { title: "My activity | SPRPTA" };

type Params = Promise<{ tab?: string; id?: string }>;

// Complaints and suggestions are both read here, while the page is built. ?tab= picks the tab, ?id= opens one item.
async function Activity({ searchParams }: { searchParams: Params }) {
  const [complaints, suggestions, { tab, id }] = await Promise.all([loadComplaints(), loadSuggestions(), searchParams]);
  if (!complaints.ok || !suggestions.ok) {
    return (
      <Card>
        <p className="text-[0.9rem] font-bold text-error">Your activity could not be loaded.</p>
        <p className="text-[0.78rem] text-muted">{!complaints.ok ? complaints.message : !suggestions.ok && suggestions.message}</p>
      </Card>
    );
  }
  const selected = Number(id);
  const open: ActivityTab = tab === "suggestions" ? "suggestions" : "complaints";
  return (
    <MyActivity
      complaints={complaints.data}
      suggestions={suggestions.data}
      tab={open}
      selectedId={Number.isInteger(selected) ? selected : null}
    />
  );
}

export default function Page({ searchParams }: { searchParams: Params }) {
  return (
    <Suspense fallback={<CpComplaintsSkeleton />}>
      <Reveal>
        <Activity searchParams={searchParams} />
      </Reveal>
    </Suspense>
  );
}

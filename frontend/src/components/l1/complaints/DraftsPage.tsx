"use client";

import type { ComplaintPage } from "@/components/l1/dashboard/api";
import { ComplaintsList } from "./ComplaintsList";

// Draft Complaints: the officer's own complaints in one status, opened in the form to be finished.
export function DraftsPage({ initial }: { initial?: ComplaintPage }) {
  return (
    <ComplaintsList
      title="Draft Complaints"
      subtitle="Complaints you started and saved. Open one to continue editing; the evidence and your corrections are kept."
      filter="draft"
      scope="mine"
      fixed
      emptyText="No drafts. A complaint you save without sending appears here."
      initial={initial}
    />
  );
}

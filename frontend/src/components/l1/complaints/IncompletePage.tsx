"use client";

import type { ComplaintPage } from "@/components/l1/dashboard/api";
import { ComplaintsList } from "./ComplaintsList";

// Incomplete Cases: the officer's own complaints in one status, opened in the form to be finished.
export function IncompletePage({ initial }: { initial?: ComplaintPage }) {
  return (
    <ComplaintsList
      title="Incomplete Cases"
      subtitle="Complaints saved as incomplete because information is missing. Open one to complete it."
      filter="incomplete"
      scope="mine"
      fixed
      emptyText="No incomplete cases."
      initial={initial}
    />
  );
}

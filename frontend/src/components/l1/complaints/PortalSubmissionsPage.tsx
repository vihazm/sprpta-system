"use client";

import type { ComplaintPage } from "@/components/l1/dashboard/api";
import { ComplaintsList } from "./ComplaintsList";
import { PortalSuggestions } from "./PortalSuggestions";

// Complaints the public sent through the portal, waiting for Level 1's first check. Each opens in the complaint form,
// where Level 1 checks the bus, sets the severity and forwards, rejects or keeps it as incomplete.
// Below them, the suggestions and commendations sent through the portal, which Level 1 also checks first.
// `initial` is the first view, loaded on the server together with the page.
export function PortalSubmissionsPage({ initial }: { initial?: ComplaintPage }) {
  return (
    <div className="flex flex-col gap-5">
      <ComplaintsList
        title="Portal submissions"
        subtitle="Complaints the public sent through the portal, waiting for your check."
        filter="submitted"
        scope="all"
        fixed
        emptyText="No portal submissions are waiting. They appear here as complainants send them."
        initial={initial}
      />
      <PortalSuggestions />
    </div>
  );
}

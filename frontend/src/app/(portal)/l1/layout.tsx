import type { ReactNode } from "react";
import { NotificationCenter } from "@/components/l1/notifications/NotificationCenter";
import { GlideShell } from "@/components/portal/GlideShell";

// Level 1 office staff area. Everything under /l1 requires the "l1" role.
export default function L1Layout({ children }: { children: ReactNode }) {
  return (
    <GlideShell role="l1" tools={<NotificationCenter />}>
      {children}
    </GlideShell>
  );
}

import type { ReactNode } from "react";
import { GlideShell } from "@/components/portal/GlideShell";

// Implementing staff area. Everything under /is requires the "implementing_staff" role.
export default function ImplementingStaffLayout({ children }: { children: ReactNode }) {
  return <GlideShell role="implementing_staff">{children}</GlideShell>;
}

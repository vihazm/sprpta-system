import type { ReactNode } from "react";
import { CrimsonShell } from "@/components/portal/CrimsonShell";

// Implementing staff area. Everything under /is requires the "implementing_staff" role.
export default function ImplementingStaffLayout({ children }: { children: ReactNode }) {
  return <CrimsonShell role="implementing_staff">{children}</CrimsonShell>;
}

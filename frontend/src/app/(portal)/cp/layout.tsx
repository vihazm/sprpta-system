import type { ReactNode } from "react";
import { CrimsonShell } from "@/components/portal/CrimsonShell";

// Complainant portal area. Everything under /cp requires the "cp" role.
export default function ComplainantLayout({ children }: { children: ReactNode }) {
  return <CrimsonShell role="cp">{children}</CrimsonShell>;
}

import type { ReactNode } from "react";
import { GlideShell } from "@/components/portal/GlideShell";

// Complainant portal area. Everything under /cp requires the "cp" role.
export default function ComplainantLayout({ children }: { children: ReactNode }) {
  return <GlideShell role="cp">{children}</GlideShell>;
}

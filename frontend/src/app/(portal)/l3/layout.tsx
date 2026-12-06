import type { ReactNode } from "react";
import { GlideShell } from "@/components/portal/GlideShell";

// Level 3 chairman area. Everything under /l3 requires the "l3" role.
export default function L3Layout({ children }: { children: ReactNode }) {
  return <GlideShell role="l3">{children}</GlideShell>;
}

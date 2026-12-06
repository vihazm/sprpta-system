import type { ReactNode } from "react";
import { GlideShell } from "@/components/portal/GlideShell";

// Level 2 area officer area. Everything under /l2 requires the "l2" role.
export default function L2Layout({ children }: { children: ReactNode }) {
  return <GlideShell role="l2">{children}</GlideShell>;
}

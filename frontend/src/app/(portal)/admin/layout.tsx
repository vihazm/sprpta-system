import type { ReactNode } from "react";
import { GlideShell } from "@/components/portal/GlideShell";

// System administrator area. Everything under /admin requires the "admin" role.
export default function AdminLayout({ children }: { children: ReactNode }) {
  return <GlideShell role="admin">{children}</GlideShell>;
}

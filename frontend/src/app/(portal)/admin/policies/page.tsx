import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PolicyDemo } from "@/components/admin/PolicyDemo";
import { WelcomePanel } from "@/components/portal/WelcomePanel";

export const metadata: Metadata = { title: "Policy library | SPRPTA" };

export default function Page() {
  if (process.env.NODE_ENV !== "development") notFound();
  return (
    <WelcomePanel screen="Policy library">
      <PolicyDemo />
    </WelcomePanel>
  );
}

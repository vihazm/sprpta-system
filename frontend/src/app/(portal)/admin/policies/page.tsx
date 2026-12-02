import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PolicyVersions } from "@/components/admin/PolicyVersions";
import { WelcomePanel } from "@/components/portal/WelcomePanel";

export const metadata: Metadata = { title: "Policy documents | SPRPTA" };

export default function Page() {
  if (process.env.NODE_ENV !== "development") notFound();
  return (
    <WelcomePanel screen="Policy documents">
      <PolicyVersions />
    </WelcomePanel>
  );
}

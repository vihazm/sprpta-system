import type { Metadata } from "next";
import { PolicyVersions } from "@/components/admin/PolicyVersions";
import { WelcomePanel } from "@/components/portal/WelcomePanel";

export const metadata: Metadata = { title: "Policy documents | SPRPTA" };

export default function Page() {
  return (
    <WelcomePanel screen="Policy documents">
      <PolicyVersions />
    </WelcomePanel>
  );
}

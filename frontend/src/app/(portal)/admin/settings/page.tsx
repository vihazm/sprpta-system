import type { Metadata } from "next";
import { Suspense } from "react";
import { SettingsPage } from "@/components/admin/settings/SettingsPage";
import { SettingsSkeleton } from "@/components/portal/PageSkeletons";
import { Reveal } from "@/components/portal/Reveal";
import { WelcomePanel } from "@/components/portal/WelcomePanel";

export const metadata: Metadata = { title: "Settings | SPRPTA" };

export default function Page() {
  return (
    <WelcomePanel screen="Settings">
      <Suspense fallback={<SettingsSkeleton />}>
        <Reveal>
          <SettingsPage />
        </Reveal>
      </Suspense>
    </WelcomePanel>
  );
}

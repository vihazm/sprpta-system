import type { Metadata } from "next";
import { PersonDirectory } from "@/components/l1/directory/PersonDirectory";
import { WelcomePanel } from "@/components/portal/WelcomePanel";

export const metadata: Metadata = { title: "Conductor directory | SPRPTA" };

export default function Page() {
  return (
    <WelcomePanel screen="Conductor directory">
      <PersonDirectory type="conductor" />
    </WelcomePanel>
  );
}

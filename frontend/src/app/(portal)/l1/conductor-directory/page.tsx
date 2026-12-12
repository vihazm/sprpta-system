import type { Metadata } from "next";
import { PersonDirectory } from "@/components/l1/directory/PersonDirectory";
import { L1Page } from "@/components/l1/L1Page";

export const metadata: Metadata = { title: "Conductor Directory | SPRPTA" };

export default function Page() {
  return (
    <L1Page title="Conductor Directory" subtitle="A read-only list of conductors. Records are managed by the System Administrator.">
      <PersonDirectory kind="conductor" />
    </L1Page>
  );
}

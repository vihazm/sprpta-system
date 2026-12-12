import type { Metadata } from "next";
import { DuplicateCheck } from "@/components/l1/entry/DuplicateCheck";
import { L1Page } from "@/components/l1/L1Page";

export const metadata: Metadata = { title: "Duplicate Check | SPRPTA" };

export default function Page() {
  return (
    <L1Page title="Duplicate Check" subtitle="Look for earlier complaints about the same bus.">
      <DuplicateCheck />
    </L1Page>
  );
}

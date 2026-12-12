import type { Metadata } from "next";
import { L1Page } from "@/components/l1/L1Page";
import { VehicleLookup } from "@/components/l1/lookup/VehicleLookup";

export const metadata: Metadata = { title: "Bus & permit lookup | SPRPTA" };

export default function Page() {
  return (
    <L1Page title="Bus & permit lookup">
      <VehicleLookup />
    </L1Page>
  );
}

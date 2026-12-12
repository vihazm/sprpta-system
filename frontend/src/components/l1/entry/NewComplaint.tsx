"use client";

import { useSearchParams } from "next/navigation";
import { useRef, useState } from "react";
import { Card, muted } from "@/components/dashboard/ui";
import type { Intake } from "@/components/l1/intake/api";
import { IntakeWorkspace, type Prefill } from "@/components/l1/intake/IntakeWorkspace";
import { ComplaintForm } from "./ComplaintForm";
import type { FormOptions } from "./types";

// The full New complaint screen (UI-L1-03): the same form as the dashboard's Quick entry.
// With ?id=12 in the address it continues that saved draft or incomplete complaint; with ?trip=5 it starts
// a new one filled in from that daily record (Use Details in Complaint, in the Bus & Permit Lookup). With both,
// the saved complaint's bus is replaced by that record.
export function NewComplaint({ options }: { options?: FormOptions }) {
  const params = useSearchParams();
  const positive = (text: string | null) => (/^[1-9]\d{0,15}$/.test(text ?? "") ? Number(text) : undefined);
  const complaintId = positive(params.get("id"));
  const tripId = positive(params.get("trip")); // a daily record chosen in the Bus & Permit Lookup
  const [prefill, setPrefill] = useState<Prefill | undefined>();
  const [intake, setIntake] = useState<Intake | null>(null);
  const formTop = useRef<HTMLDivElement>(null);

  return (
    <div className="flex flex-col gap-5">
    {!complaintId && options && (
      <IntakeWorkspace
        mediums={options.mediums}
        onPrefill={setPrefill}
        onIntake={setIntake}
        onManual={() => formTop.current?.scrollIntoView({ behavior: "smooth" })}
      />
    )}
    <div ref={formTop}>
    <Card>
      <div>
        <h2 className="text-[1.25rem] font-extrabold tracking-[-0.015em]">
          {complaintId ? "Continue a complaint" : "Complaint details"}
        </h2>
        <p className={`mt-0.5 ${muted}`}>
          Enter a complaint that reached SPRPTA by email, letter, WhatsApp, SMS or any other way. Details filled in from
          the records are shown in green.
        </p>
      </div>
      <ComplaintForm complaintId={complaintId} tripId={tripId} initialOptions={options} prefill={prefill} intake={intake} />
    </Card>
    </div>
    </div>
  );
}

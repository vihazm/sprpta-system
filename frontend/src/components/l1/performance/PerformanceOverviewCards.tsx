import { Card, bigNumber, muted } from "@/components/dashboard/ui";
import type { PerformanceOverview } from "./types";

// Four figures, each counted by the database from registered people and decided complaints.
export function PerformanceOverviewCards({ overview }: { overview: PerformanceOverview | undefined }) {
  const figure = (n: number | undefined) => (n === undefined ? "–" : n.toLocaleString("en-GB"));
  const cards = [
    { label: "Registered Drivers", value: overview?.registeredDrivers, note: "Active drivers on record" },
    { label: "Registered Conductors", value: overview?.registeredConductors, note: "Active conductors on record" },
    { label: "Confirmed Violations", value: overview?.confirmedViolations, note: "Complaints decided as substantiated" },
    {
      label: "Personnel Requiring Review",
      value: overview?.personnelRequiringReview,
      note: overview ? `Score under ${overview.policy.reviewBelow}` : "Score under the review level",
    },
  ];
  return (
    <div className="grid grid-cols-1 gap-3 min-[560px]:grid-cols-2 min-[1100px]:grid-cols-4" aria-label="Performance summary">
      {cards.map((c) => (
        <Card key={c.label} className="!gap-1.5 !p-5">
          <p className={`${muted} font-bold`}>{c.label}</p>
          <p className={`${bigNumber} text-[2.2rem] text-[#202631]`}>{figure(c.value)}</p>
          <p className={muted}>{c.note}</p>
        </Card>
      ))}
    </div>
  );
}

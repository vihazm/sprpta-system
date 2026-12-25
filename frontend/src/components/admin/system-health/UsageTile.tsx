import { Card, CardHeading, Chip, StatusDot, bigNumber, muted, type Tone } from "@/components/dashboard/ui";

// What a service did in the last 24 hours, counted from its log: the AI model and the messages.
export function UsageTile({
  name,
  state,
  value,
  unit,
  note,
  className = "",
}: {
  name: string;
  state: { label: string; tone: Tone };
  value: number;
  unit: string;
  note: string;
  className?: string;
}) {
  return (
    <Card className={`${state.tone === "warn" ? "!bg-amber-50" : ""} ${className}`}>
      <CardHeading
        title={name}
        action={
          <Chip tone={state.tone}>
            <StatusDot tone={state.tone} />
            {state.label}
          </Chip>
        }
      />
      <p className={`${bigNumber} text-[2.75rem]`}>
        {value}
        <span className="ml-1.5 text-[1.1rem] font-bold text-muted">{unit}</span>
      </p>
      <p className={muted}>{note}</p>
    </Card>
  );
}

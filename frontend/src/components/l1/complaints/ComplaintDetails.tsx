import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, Chip, PillLink, muted } from "@/components/dashboard/ui";
import { api } from "@/lib/api-client";

type ComplaintView = {
  id: number;
  reference_number: string | null;
  status: string;
  editable: boolean;
  details: { label: string; value: string }[];
  description: string | null;
  attachments: string[];
  timeline: { status: string; at: string }[];
};

export const loadComplaintDetails = (id: number) => api<ComplaintView>(`/api/l1/complaints/${id}/details`);

// Dates arrive in local time; they are shown as written so the server and the browser cannot disagree.
const when = (iso: string) => `${iso.slice(0, 10).split("-").reverse().join("/")}, ${iso.slice(11, 16)}`;

// One complaint, read-only: what was entered and the statuses it has reached. Nothing from the review is shown.
export function ComplaintDetails({ complaint }: { complaint?: ComplaintView }) {
  if (!complaint) {
    return (
      <Card>
        <Note tone="alert">That complaint could not be loaded.</Note>
        <PillLink className="self-start" href="/l1/complaints">
          Back to My Complaints
        </PillLink>
      </Card>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-4 min-[1200px]:grid-cols-12">
      <Card className="min-[1200px]:col-span-8">
        <CardHeading
          title={complaint.reference_number ?? "No reference number"}
          subtitle="The details as they were entered. This page is read-only."
          action={<Chip tone="brand">{complaint.status}</Chip>}
        />
        <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
          {complaint.details.map((detail) => (
            <div key={detail.label}>
              <dt className="text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted">{detail.label}</dt>
              <dd className="break-words text-[0.88rem] font-semibold">{detail.value}</dd>
            </div>
          ))}
        </dl>
        {complaint.description && (
          <div className="rounded-[1.1rem] bg-[#faf6f7] px-4 py-3">
            <p className="text-[0.69rem] font-bold uppercase tracking-[0.07em] text-muted">Description</p>
            <p className="mt-1 whitespace-pre-wrap break-words text-[0.86rem] leading-[1.55]">{complaint.description}</p>
          </div>
        )}
        {complaint.attachments.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <span className={muted}>Evidence:</span>
            {complaint.attachments.map((name, index) => (
              <Chip key={`${index}-${name}`}>{name}</Chip>
            ))}
          </div>
        )}
        <div className="flex flex-wrap gap-2.5">
          <PillLink href="/l1/complaints">Back to My Complaints</PillLink>
          {complaint.editable && (
            <PillLink primary href={`/l1/new-complaint?id=${complaint.id}`}>
              Open in the form
            </PillLink>
          )}
        </div>
      </Card>

      <Card className="self-start min-[1200px]:col-span-4">
        <CardHeading title="Timeline" subtitle="Each status the case has reached." />
        <ol className="m-0 flex list-none flex-col gap-3 p-0">
          {complaint.timeline.map((step) => (
            <li key={step.status} className="flex gap-3">
              <span aria-hidden="true" className="mt-1.5 size-[0.55rem] flex-none rounded-full bg-crimson" />
              <span>
                <span className="block text-[0.84rem] font-extrabold">{step.status}</span>
                <span className={`block tabular-nums ${muted}`}>{when(step.at)}</span>
              </span>
            </li>
          ))}
        </ol>
      </Card>
    </div>
  );
}

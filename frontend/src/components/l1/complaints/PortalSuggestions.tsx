"use client";

import { useCallback, useEffect, useState } from "react";
import { TIME_ZONE } from "@/components/dashboard/dates";
import { ConfirmDialog } from "@/components/dashboard/ConfirmDialog";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, Chip, PillButton, muted } from "@/components/dashboard/ui";
import { PersonPicker } from "@/components/l1/entry/PersonPicker";
import { api } from "@/lib/api-client";
import { notify } from "@/lib/notify";

const URL = "/api/l1/recommendations/portal";

type Waiting = {
  id: number;
  recommendation_type: "improvement" | "commendation";
  title: string;
  details: string;
  person_note: string | null;
  complainant: string | null;
  contact: string | null;
  submitted_at: string;
};

const when = new Intl.DateTimeFormat("en-GB", { timeZone: TIME_ZONE, day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/**
 * Suggestions and commendations the public sent through the portal, waiting for the Level 1 check (as every portal
 * submission is). Accept puts one into the recommendation register as New (a commendation needs the person, picked
 * from the records); Reject closes it with a reason. After that Level 1 does not see it again.
 */
export function PortalSuggestions() {
  const [items, setItems] = useState<Waiting[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    const result = await api<Waiting[]>(URL);
    if (result.ok) {
      setItems(result.data);
      setError("");
    } else setError(result.message);
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the first load of the list
    void load();
  }, [load]);

  const done = (id: number) => setItems((list) => (list ?? []).filter((s) => s.id !== id));

  return (
    <Card>
      <CardHeading
        title="Suggestions and commendations"
        subtitle="Sent through the portal, waiting for your check"
        action={<Chip tone="brand">{items ? `${items.length} waiting` : "Loading…"}</Chip>}
      />
      {error && <Note tone="alert">{error}</Note>}
      {items && items.length === 0 && (
        <p className={muted}>No suggestions are waiting. They appear here as complainants send them.</p>
      )}
      <ul className="m-0 flex list-none flex-col gap-3 p-0">
        {(items ?? []).map((s) => (
          <WaitingItem key={s.id} item={s} onDone={() => done(s.id)} />
        ))}
      </ul>
      <Note className="mt-auto">
        Accept puts it into the recommendation register for Level 2 and Level 3. Reject it if it is spam or not a real
        suggestion.
      </Note>
    </Card>
  );
}

function WaitingItem({ item, onDone }: { item: Waiting; onDone: () => void }) {
  const praise = item.recommendation_type === "commendation";
  const [personId, setPersonId] = useState<number | null>(null);
  const [personName, setPersonName] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const [busy, setBusy] = useState(false);

  async function accept() {
    if (praise && personId === null) {
      return notify.error("Pick the person", "Find the person being praised in the records first.");
    }
    setBusy(true);
    const result = await api<null>(`${URL}/${item.id}/accept`, {
      method: "POST",
      body: { subject_person_id: praise ? personId : null },
    });
    setBusy(false);
    if (!result.ok) return notify.error("Not accepted", result.message);
    notify.success("Added to the register", "Level 2 and Level 3 can see it now.");
    onDone();
  }

  async function reject(reason: string) {
    setBusy(true);
    const result = await api<null>(`${URL}/${item.id}/reject`, { method: "POST", body: { reason } });
    setBusy(false);
    setRejecting(false);
    if (!result.ok) return notify.error("Not rejected", result.message);
    notify.success("Rejected", "The complainant sees it as closed (not accepted).");
    onDone();
  }

  return (
    <li className="flex flex-col gap-3 rounded-[1.25rem] bg-[#f7f4f5] p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <p className="text-[0.9rem] font-extrabold">{item.title}</p>
          <p className={muted}>
            {item.complainant ?? "Name not given"}
            {item.contact && ` · ${item.contact}`} · {when.format(new Date(item.submitted_at))}
          </p>
        </div>
        <Chip tone={praise ? "ok" : "info"}>{praise ? "Commendation" : "Improvement suggestion"}</Chip>
      </div>
      <p className="m-0 whitespace-pre-wrap text-[0.85rem] leading-[1.5] text-slate-ink">{item.details}</p>
      {praise && (
        <>
          <p className="m-0 text-[0.8rem]">
            <span className="font-bold">Who they praise: </span>
            {item.person_note}
          </p>
          <PersonPicker
            id={`portal-person-${item.id}`}
            label="Person commended"
            name={personName}
            personId={personId}
            placeholder="Search by name"
            hint="Match what the complainant wrote to a person in the records."
            onChange={(person) => {
              setPersonName(person.name);
              setPersonId(person.id);
            }}
          />
        </>
      )}
      <div className="flex flex-wrap gap-2">
        <PillButton primary disabled={busy} onClick={() => void accept()}>
          Accept
        </PillButton>
        <PillButton disabled={busy} onClick={() => setRejecting(true)}>
          Reject
        </PillButton>
      </div>
      {rejecting && (
        <ConfirmDialog
          title="Reject this submission?"
          confirmLabel="Reject"
          reasonLabel="Reason"
          reasonMax={1000}
          busy={busy}
          onConfirm={(reason) => void reject(reason)}
          onCancel={() => setRejecting(false)}
        >
          “{item.title}” will not go into the recommendation register. The complainant will see it as closed (not
          accepted).
        </ConfirmDialog>
      )}
    </li>
  );
}

import type { Reading } from "./api";
import type { ComplaintFields, ReportedDetails } from "./types";

// Puts a reading into the form. Only empty boxes are filled, so nothing the officer typed is replaced.

type TextField = "vehicleNumber" | "date" | "incidentTime" | "name" | "mobile" | "email" | "subject" | "description";

const FORM: Record<string, { key: TextField; label: string }> = {
  vehicle_number: { key: "vehicleNumber", label: "Vehicle number" },
  date: { key: "date", label: "Incident date" },
  incident_time: { key: "incidentTime", label: "Incident time" },
  name: { key: "name", label: "Complainant name" },
  mobile: { key: "mobile", label: "Mobile number" },
  email: { key: "email", label: "Email address" },
  subject: { key: "subject", label: "Subject" },
  description: { key: "description", label: "Description" },
};

const REPORTED: Record<string, { key: keyof ReportedDetails; label: string }> = {
  driver_name: { key: "driverName", label: "Driver name" },
  conductor_name: { key: "conductorName", label: "Conductor name" },
  route_number: { key: "routeNumber", label: "Route number" },
  origin: { key: "origin", label: "Start" },
  destination: { key: "destination", label: "Destination" },
  fare: { key: "fare", label: "Fare" },
  ticket_number: { key: "ticketNumber", label: "Ticket number" },
};

const CONTACT = ["name", "mobile", "email"];

export function fillForm(values: ComplaintFields, reading: Reading, today: string) {
  const next: ComplaintFields = { ...values, reported: { ...values.reported } };
  const filled: string[] = [];
  const kept: string[] = []; // read, but the form already had something else

  for (const [field, raw] of Object.entries(reading.fields)) {
    const value = String(raw);
    if (field === "category_id") {
      if (next.categoryId === null) {
        next.categoryId = Number(value);
        filled.push("Issue category");
      } else if (next.categoryId !== Number(value)) kept.push("Issue category");
      continue;
    }
    if (values.anonymous && CONTACT.includes(field)) continue;
    // With a verified daily record selected, the bus and date come from the record.
    if (values.tripId !== null && (field === "vehicle_number" || field === "date")) continue;

    const form = FORM[field];
    const reported = REPORTED[field];
    if (form) {
      // Today's date is only the form's starting value, so a date written in the complaint replaces it.
      const empty = next[form.key] === "" || (field === "date" && next.date === today);
      if (empty) {
        next[form.key] = value;
        filled.push(form.label);
      } else if (next[form.key] !== value) kept.push(form.label);
    } else if (reported) {
      if (next.reported[reported.key] === "") {
        next.reported[reported.key] = value;
        filled.push(reported.label);
      } else if (next.reported[reported.key] !== value) kept.push(reported.label);
    }
  }
  return { next, filled, kept };
}

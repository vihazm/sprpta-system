import type { ComplaintFields, FormOptions, VehicleRecord } from "./types";

// Hints beside the fields, worked out from the records the form already holds. They are only advice: nothing here
// is saved, and only the server's forwarding rules can stop a complaint.

export type FieldState = "verified" | "check" | "wrong" | "missing";
export type Check = { state: FieldState; text: string };

const OLD_AFTER_DAYS = 30;
const MISSING: Check = { state: "missing", text: "Needed before forwarding." };

export function fieldChecks({
  values,
  vehicle,
  vehicleMissing,
  busVerification,
  options,
  started, // a draft exists, so empty required fields are worth pointing out
  today,
}: {
  values: ComplaintFields;
  vehicle: VehicleRecord | null;
  vehicleMissing: boolean;
  busVerification: string | null;
  options: FormOptions;
  started: boolean;
  today: string;
}): Partial<Record<keyof ComplaintFields, Check>> {
  const checks: Partial<Record<keyof ComplaintFields, Check>> = {};
  const missing = (field: keyof ComplaintFields, empty: boolean) => {
    if (started && empty) checks[field] = MISSING;
  };

  missing("name", !values.anonymous && values.name.trim() === "");
  missing("mediumId", values.mediumId === null);
  missing("targetId", values.targetId === null);
  missing("categoryId", values.categoryId === null);
  missing("severityId", values.severityId === null);
  missing("subject", values.subject.trim() === "");
  missing("description", values.description.trim() === "");

  // The bus
  if (vehicleMissing) checks.vehicleNumber = { state: "wrong", text: "No vehicle on record has this number." };
  else if (!vehicle) missing("vehicleNumber", values.vehicleNumber.trim() === "");
  else if (busVerification === "not_operated") {
    checks.vehicleNumber = { state: "wrong", text: "The daily records say this bus did not run that day." };
  } else if (busVerification === "trip_cancelled") {
    checks.vehicleNumber = { state: "wrong", text: "The daily records say this trip was cancelled." };
  } else if (!vehicle.permit) checks.vehicleNumber = { state: "check", text: "No active permit on record." };
  else checks.vehicleNumber = { state: "verified", text: "Matches a vehicle on record." };

  // The date
  if (values.date === "") missing("date", true);
  else if (values.date > today) checks.date = { state: "wrong", text: "This date is in the future." };
  else if ((Date.parse(today) - Date.parse(values.date)) / 86_400_000 > OLD_AFTER_DAYS) {
    checks.date = { state: "check", text: `More than ${OLD_AFTER_DAYS} days ago.` };
  }

  // The route, against the bus's permits
  const permitted = vehicle?.permitRouteIds ?? [];
  if (values.routeId === null) {
    if (permitted.length > 1) {
      checks.routeId = { state: "check", text: `This bus has permits for ${permitted.length} routes. Choose one.` };
    } else missing("routeId", true);
  } else if (permitted.length > 0) {
    checks.routeId = permitted.includes(values.routeId)
      ? { state: "verified", text: "Matches the bus's permit." }
      : { state: "check", text: "Not the route on this bus's permit." };
  }

  // The category, against who the complaint is about
  const category = options.categories.find((c) => c.id === values.categoryId);
  if (category && values.targetId !== null && category.targetIds.includes(values.targetId)) {
    checks.categoryId = { state: "verified", text: "Used for this kind of complaint." };
  }

  return checks;
}

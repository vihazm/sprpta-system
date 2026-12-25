import { api } from "@/lib/api-client";

export type RecordStatus = "draft" | "approved" | "published";

export type Trip = {
  id: number;
  service_date: string;
  vehicle_number: string;
  permit_number: string;
  route: string;
  departure_time: string;
  origin: string;
  destination: string;
  status: RecordStatus;
  driver: string | null;
  conductor: string | null;
};

export type TripList = { items: Trip[]; total: number };

const BASE = "/api/admin/duty-records/trips";

export function loadTrips(status: RecordStatus | null, date: string) {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (date) params.set("service_date", date);
  return api<TripList>(`${BASE}?${params}`);
}

export const moveTrip = (id: number, step: "approve" | "publish") =>
  api<Trip>(`${BASE}/${id}/${step}`, { method: "POST" });

import { api } from "@/lib/api-client";

export type Deadlines = {
  late: number;
  due_today: number;
  waiting: number;
  cases: {
    id: number;
    reference_number: string | null;
    subject: string | null;
    status: string;
    state: "late" | "due_today" | "waiting";
    due_date: string | null;
  }[];
};

// Apart from the card so the server can read it while the page is built.
export const loadDeadlines = () => api<Deadlines>("/api/l1/dashboard/deadlines");

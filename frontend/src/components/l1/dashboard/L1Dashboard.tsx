import type { ApiResult } from "@/lib/api-client";
import { getSession } from "@/lib/session";
import { listComplaints, loadAnalytics, loadDashboard, loadOverview } from "./api";
import { DashboardProvider } from "./DashboardData";
import { DashboardView } from "./DashboardView";

// What was read, or nothing when it could not be: the browser then reads that part itself, as it always did.
const dataOf = <T,>(result: ApiResult<T>) => (result.ok ? result.data : undefined);

// The Level 1 office staff landing page (UC-L1-12). Every figure is read from the backend together, while the
// page is built, so the cards arrive filled in. The browser reads them again after a complaint is saved.
export async function L1Dashboard() {
  const [user, summary, overview, analytics, recent] = await Promise.all([
    getSession(),
    loadDashboard(),
    loadOverview(),
    loadAnalytics(),
    listComplaints({ status: null, target: null, scope: "mine", search: "", page: 1 }),
  ]);
  if (!user) return null; // the shell has already redirected unauthenticated visitors

  return (
    <DashboardProvider initial={dataOf(summary)}>
      <DashboardView
        name={user.name}
        initial={{ overview: dataOf(overview), analytics: dataOf(analytics), recent: dataOf(recent)?.rows.slice(0, 5) }}
      />
    </DashboardProvider>
  );
}

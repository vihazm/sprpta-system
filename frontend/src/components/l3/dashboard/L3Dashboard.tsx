import { formatToday, greeting } from "@/components/dashboard/dates";
import { DashboardHero, HeroButton } from "@/components/dashboard/DashboardHero";
import { Note } from "@/components/dashboard/Note";
import { getSession } from "@/lib/session";
import { loadDashboard } from "../api";
import { EscalatedToMe } from "./EscalatedToMe";
import { OverdueCases } from "./OverdueCases";
import { RecentActivity } from "./RecentActivity";
import { RecommendationsCard } from "./RecommendationsCard";
import { StatusOverview } from "./StatusOverview";

// The Level 3 chairman landing page (UC-L3-01): the escalated cases waiting for a decision, system-wide figures,
// overdue alerts, recommendations and recent activity. Everything is read from the backend while the page is built.
export async function L3Dashboard() {
  const [user, board] = await Promise.all([getSession(), loadDashboard()]);
  if (!user) return null; // the shell has already redirected unauthenticated visitors
  if (!board.ok) return <Note tone="alert">{board.message}</Note>;

  const data = board.data;
  const { month, counts } = data;
  const waiting = counts.escalated ?? 0;
  const now = new Date();

  return (
    <div className="flex flex-col gap-4">
      <DashboardHero
        date={`${formatToday(now)} · All areas`}
        title={`${greeting(user.name, now)} ${
          waiting === 0 ? "No case is" : `${waiting} ${waiting === 1 ? "case is" : "cases are"}`
        } waiting for your decision.`}
        intro={`${counts.overdue} ${counts.overdue === 1 ? "case is" : "cases are"} past a time target, ${
          data.overdueAtLevel2
        } of them at Level 2.`}
        actions={
          <>
            <HeroButton filled href="/l3/escalated?view=waiting">
              Decide escalated cases
            </HeroButton>
            <HeroButton href="/l3/statistics">View statistics</HeroButton>
          </>
        }
        summaryTitle="This month, all areas"
        tiles={[
          { value: month.received, label: "Received" },
          { value: month.closed, label: "Closed" },
          { value: month.overdue, label: "Overdue now" },
        ]}
        summaryNote={`${counts.all} registered cases in total · ${counts.rejected ?? 0} rejected`}
      />

      <div className="grid grid-cols-1 gap-4 min-[1200px]:grid-cols-12">
        <EscalatedToMe cases={data.escalated} total={waiting} className="min-[1200px]:col-span-8" />
        <StatusOverview counts={counts} overdueAtLevel2={data.overdueAtLevel2} className="min-[1200px]:col-span-4" />
        <OverdueCases cases={data.overdue} total={counts.overdue} className="min-[1200px]:col-span-6" />
        <RecommendationsCard recommendations={data.recommendations} className="min-[1200px]:col-span-6" />
        <RecentActivity activity={data.activity} className="min-[1200px]:col-span-12" />
      </div>
    </div>
  );
}

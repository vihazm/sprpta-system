import Link from "next/link";
import { Icon } from "@/components/dashboard/icons";
import { Note } from "@/components/dashboard/Note";
import { Card, CardHeading, Chip, PillLink, muted } from "@/components/dashboard/ui";
import { RECOMMENDATION_STATUS_LABEL, RECOMMENDATION_TONE, RECOMMENDATION_TYPE_LABEL, shortDate } from "@/components/l2/format";
import type { RecommendationStatus } from "@/components/l2/types";
import type { L3DashboardData } from "../types";

// Recommendations entered by Level 1 by status, and the newest ones. Only Level 3 changes their status.
export function RecommendationsCard({
  recommendations,
  className = "",
}: {
  recommendations: L3DashboardData["recommendations"];
  className?: string;
}) {
  const { counts, latest } = recommendations;
  const statuses = (Object.keys(RECOMMENDATION_STATUS_LABEL) as RecommendationStatus[]).filter((s) => counts[s] > 0);

  return (
    <Card className={className}>
      <CardHeading
        title="Recommendations"
        subtitle={`${counts.all} in the register · only you change their status`}
        action={<PillLink href="/l3/recommendations">Open register</PillLink>}
      />
      {statuses.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {statuses.map((s) => (
            <Chip key={s} tone={RECOMMENDATION_TONE[s]}>
              {RECOMMENDATION_STATUS_LABEL[s]} · {counts[s]}
            </Chip>
          ))}
        </div>
      )}
      {latest.length === 0 && <Note>No recommendations have been entered yet.</Note>}
      <ul className="m-0 flex list-none flex-col p-0">
        {latest.map((item) => (
          <li key={item.id} className="border-t border-[#f1ebed] first:border-t-0">
            <Link href={`/l3/recommendations/${item.id}`} className="focus-ring flex items-center gap-3 rounded-xl py-2.5 hover:bg-[#faf6f7]">
            <span className="flex size-9 flex-none items-center justify-center rounded-xl bg-crimson/10 text-crimson-hover">
              <Icon name="bulb" size={17} />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[0.81rem] font-extrabold">{item.title}</span>
              <span className={muted}>
                {RECOMMENDATION_TYPE_LABEL[item.type]} · {shortDate(item.createdAt)}
              </span>
            </span>
            <Chip tone={RECOMMENDATION_TONE[item.status]}>{RECOMMENDATION_STATUS_LABEL[item.status]}</Chip>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}

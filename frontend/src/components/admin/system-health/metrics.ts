import type { Tone } from "../dashboard/types";
import { formatBytes, formatSince } from "./format";
import { STATE_LABEL, STATE_TONE } from "./status";
import type { ServiceMetric, SystemHealthData } from "./types";

const TREND_POINTS = 24; // the last six hours, in 15 minute steps

/** One tile for each service the backend checks. */
export function buildMetrics(data: SystemHealthData): ServiceMetric[] {
  const { database, apiStartedAt } = data;
  const notes = {
    web: "Reached by the API once a minute.",
    api: `Running since ${formatSince(apiStartedAt)}.`,
    database: `${database.connections} of ${database.maxConnections} connections in use. Size ${formatBytes(database.sizeBytes)}.`,
  };

  return data.services.map((service) => ({
    name: service.name,
    status: STATE_LABEL[service.state],
    tone: STATE_TONE[service.state],
    value: service.latencyMs === null ? "–" : String(service.latencyMs),
    unit: service.latencyMs === null ? "" : "ms",
    note: notes[service.key],
    trend: data.series[service.key].slice(-TREND_POINTS),
  }));
}

/** The AI and messaging tiles: how much each did in the last 24 hours, and whether any of it failed. */
export function buildUsage({ ai, messaging }: SystemHealthData) {
  const aiProblems = ai.timeouts + ai.failed;
  const average = ai.averageMs === null ? "" : ` Average answer ${(ai.averageMs / 1000).toFixed(1)} s.`;
  return [
    {
      name: "AI service",
      state: usageState(ai.requests, aiProblems),
      value: ai.requests,
      unit: ai.requests === 1 ? "request" : "requests",
      note:
        ai.requests === 0
          ? "No requests to the AI model in the last 24 hours."
          : `${ai.timeouts} timed out, ${ai.failed} failed.${average}`,
    },
    {
      name: "SMS and email",
      state: usageState(messaging.sent + messaging.failed, messaging.failed),
      value: messaging.sent,
      unit: "sent",
      note:
        `${messaging.failed} failed in the last 24 hours.` +
        (messaging.providerConnected ? "" : " No email provider is set, so messages print in the backend terminal."),
    },
  ];
}

function usageState(total: number, problems: number): { label: string; tone: Tone } {
  if (problems > 0) return { label: "Errors", tone: "warn" };
  return total === 0 ? { label: "Idle", tone: "info" } : { label: "Working", tone: "ok" };
}

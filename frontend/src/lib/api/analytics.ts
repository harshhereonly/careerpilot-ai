"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { useQuery } from "@tanstack/react-query";
import { z } from "zod";

import { apiFetch } from "@/lib/api/client";

const counts = z.record(z.string(), z.number());
const rate = z.number().nullable();

export const overviewSchema = z.object({
  funnel: z.array(z.object({ stage: z.string(), count: z.number() })),
  applications_by_status: counts,
  weekly: z.array(
    z.object({
      week: z.string(),
      applied: z.number(),
      emails_sent: z.number(),
      replies: z.number(),
    }),
  ),
  outreach: z.object({
    emails_sent: z.number(),
    conversations: z.number(),
    replied_conversations: z.number(),
    positive_conversations: z.number(),
    bounced_conversations: z.number(),
    reply_rate: rate,
    positive_rate: rate,
    bounce_rate: rate,
    classifications: counts,
  }),
  follow_ups: z.object({ by_status: counts, cancel_reasons: counts }),
  sources: z.array(z.object({ source: z.string(), applications: z.number(), applied: z.number() })),
  rates: z.object({ application_to_interview: rate, interview_to_offer: rate }),
  usage: z.record(z.string(), z.object({ today: z.number(), last_30_days: z.number() })),
});
export type Overview = z.infer<typeof overviewSchema>;

export function useOverview(weeks: number) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["analytics-overview", weeks],
    queryFn: () => apiFetch(`/api/v1/analytics/overview?weeks=${weeks}`, overviewSchema),
    enabled: signedIn,
  });
}

export function percent(value: number | null): string {
  return value === null ? "—" : `${Math.round(value * 100)}%`;
}

export function weekLabel(iso: string): string {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(Date.UTC(year ?? 1970, (month ?? 1) - 1, day ?? 1)).toLocaleDateString(
    undefined,
    {
      month: "short",
      day: "numeric",
      timeZone: "UTC",
    },
  );
}

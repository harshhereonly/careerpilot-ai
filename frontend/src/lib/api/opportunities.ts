"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";

import { apiFetch, apiSend, query } from "@/lib/api/client";

const matchSchema = z.object({
  opportunity_id: z.string(),
  status: z.string(),
  score: z.number().nullable(),
  strengths: z.array(z.string()),
  gaps: z.array(z.string()),
  recommended_resume_id: z.string().nullable(),
  has_application: z.boolean(),
});

export const listingSchema = z.object({
  id: z.string(),
  title: z.string(),
  company_name: z.string(),
  company_logo_url: z.string().nullable(),
  location: z.string().nullable(),
  work_mode: z.string().nullable(),
  employment_type: z.string(),
  experience_level: z.string().nullable(),
  skills: z.array(z.string()),
  salary_min: z.number().nullable(),
  salary_max: z.number().nullable(),
  salary_currency: z.string().nullable(),
  salary_period: z.string().nullable(),
  duration_months: z.number().nullable(),
  apply_url: z.string(),
  source: z.string(),
  source_url: z.string().nullable(),
  attribution: z.string().nullable(),
  posted_at: z.string().nullable(),
  deadline: z.string().nullable(),
  status: z.string(),
  match: matchSchema.nullable(),
});
export type Listing = z.infer<typeof listingSchema>;

const partSchema = z.object({
  score: z.number(),
  weight: z.number().optional(),
  points: z.number().optional(),
  reasons: z.array(z.string()),
  gaps: z.array(z.string()),
});
export const analysisSchema = z
  .object({
    score: z.number(),
    breakdown: z.record(z.string(), partSchema),
    strengths: z.array(z.string()),
    gaps: z.array(z.string()),
    recommended_resume_id: z.string().nullable(),
    disclaimer: z.string(),
  })
  .passthrough();
export type MatchAnalysis = z.infer<typeof analysisSchema>;

export const listingDetailSchema = listingSchema.extend({
  description: z.string().nullable(),
  tags: z.array(z.string()),
  classification: z.record(z.string(), z.unknown()),
  sources: z.array(
    z.object({ source: z.string(), url: z.string().nullable(), last_seen_at: z.string() }),
  ),
  analysis: analysisSchema.nullable(),
});
export type ListingDetail = z.infer<typeof listingDetailSchema>;

const pageSchema = z.object({
  items: z.array(listingSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export type Filters = {
  kind: "internship" | "job";
  q?: string;
  work_mode?: string;
  location?: string;
  experience?: string;
  employment_type?: string;
  skill?: string;
  source?: string;
  posted_within_days?: number;
  min_score?: number;
  state?: string;
  include_dismissed?: boolean;
  sort: "match" | "newest" | "deadline" | "company";
  page: number;
  page_size?: number;
};

export function useListings(filters: Filters) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["listings", filters],
    queryFn: () => apiFetch(`/api/v1/listings${query({ page_size: 20, ...filters })}`, pageSchema),
    enabled: signedIn,
    placeholderData: keepPreviousData,
  });
}

export function useListing(id: string | null) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["listing", id],
    queryFn: () => apiFetch(`/api/v1/listings/${id}`, listingDetailSchema),
    enabled: signedIn && Boolean(id),
  });
}

export function useSetListingState() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      status,
    }: {
      id: string;
      status: "new" | "saved" | "interested" | "dismissed";
    }) => apiSend(`/api/v1/listings/${id}/state`, listingDetailSchema, "PUT", { status }),
    onSuccess: (data) => {
      client.setQueryData(["listing", data.id], data);
      void client.invalidateQueries({ queryKey: ["listings"] });
      void client.invalidateQueries({ queryKey: ["opportunities"] });
    },
  });
}

const sourceStatusSchema = z.object({
  interval_hours: z.number(),
  sources: z.array(
    z.object({
      source: z.string(),
      attribution: z.string(),
      enabled: z.boolean(),
      last_status: z.string().nullable(),
      last_finished_at: z.string().nullable(),
      last_fetched: z.number().nullable(),
      last_error: z.string().nullable(),
    }),
  ),
});

export function useDiscoveryStatus() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["discovery-status"],
    queryFn: () => apiFetch("/api/v1/discovery/status", sourceStatusSchema),
    enabled: signedIn,
    staleTime: 60_000,
  });
}

export function useRematch() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiSend(
        "/api/v1/discovery/rematch",
        z.object({
          scored: z.number(),
          created: z.number(),
          updated: z.number(),
          removed: z.number(),
        }),
        "POST",
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: ["listings"] }),
  });
}

export const opportunitySchema = z.object({
  id: z.string(),
  status: z.string(),
  notes: z.string().nullable(),
  match_score: z.number().nullable(),
  listing_id: z.string().nullable(),
  title: z.string(),
  company_name: z.string(),
  location: z.string().nullable(),
  employment_type: z.string().nullable(),
  url: z.string().nullable(),
  deadline: z.string().nullable(),
  source: z.string().nullable(),
  attribution: z.string().nullable(),
  application_id: z.string().nullable(),
  application_status: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Opportunity = z.infer<typeof opportunitySchema>;

export function useMyOpportunities(status: string[], q: string) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["opportunities", status, q],
    queryFn: () =>
      apiFetch(
        `/api/v1/opportunities?${status.map((s) => `status=${s}`).join("&")}${q ? `&q=${encodeURIComponent(q)}` : ""}`,
        z.array(opportunitySchema),
      ),
    enabled: signedIn,
  });
}

export function useOpportunityMutations() {
  const client = useQueryClient();
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["opportunities"] });
    void client.invalidateQueries({ queryKey: ["listings"] });
  };
  return {
    add: useMutation({
      mutationFn: (body: Record<string, unknown>) =>
        apiSend("/api/v1/opportunities", opportunitySchema, "POST", body),
      onSuccess: refresh,
    }),
    update: useMutation({
      mutationFn: ({ id, ...body }: { id: string; status?: string; notes?: string }) =>
        apiSend(`/api/v1/opportunities/${id}`, opportunitySchema, "PATCH", body),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (id: string) => apiSend(`/api/v1/opportunities/${id}`, z.null(), "DELETE"),
      onSuccess: refresh,
    }),
  };
}

export const TYPE_LABELS: Record<string, string> = {
  internship: "Internship",
  full_time: "Full-time",
  part_time: "Part-time",
  contract: "Contract",
  other: "Type not stated",
};

export function formatPay(
  l: Pick<Listing, "salary_min" | "salary_max" | "salary_currency" | "salary_period">,
) {
  if (l.salary_min === null && l.salary_max === null) return null;
  const fmt = (n: number) =>
    new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 }).format(n);
  const range = [l.salary_min, l.salary_max]
    .filter((n): n is number => n !== null)
    .map(fmt)
    .join("–");
  return `${l.salary_currency ?? ""} ${range}${l.salary_period ? ` / ${l.salary_period}` : ""}`.trim();
}

export function timeAgo(iso: string | null): string | null {
  if (!iso) return null;
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 30) return `${days} days ago`;
  return new Date(iso).toLocaleDateString();
}

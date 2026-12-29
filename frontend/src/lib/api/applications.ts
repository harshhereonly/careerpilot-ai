"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";

import { apiFetch, apiSend } from "@/lib/api/client";

export const APPLICATION_STATUSES = [
  { value: "interested", label: "Interested" },
  { value: "researching", label: "Researching" },
  { value: "ready_to_apply", label: "Ready to apply" },
  { value: "applied", label: "Applied" },
  { value: "recruiter_contacted", label: "Recruiter contacted" },
  { value: "assessment", label: "Assessment" },
  { value: "interview_scheduled", label: "Interview scheduled" },
  { value: "offer_received", label: "Offer received" },
  { value: "rejected", label: "Rejected" },
  { value: "withdrawn", label: "Withdrawn" },
] as const;

export const OUTREACH_STATUSES = [
  { value: "not_started", label: "Not started" },
  { value: "drafting", label: "Drafting" },
  { value: "sent", label: "Sent" },
  { value: "replied", label: "Replied" },
  { value: "no_reply", label: "No reply" },
  { value: "do_not_contact", label: "Do not contact" },
] as const;

export function statusLabel(value: string): string {
  return APPLICATION_STATUSES.find((s) => s.value === value)?.label ?? value;
}

export const applicationSchema = z.object({
  id: z.string(),
  opportunity_id: z.string(),
  listing_id: z.string().nullable(),
  title: z.string(),
  company_name: z.string(),
  location: z.string().nullable(),
  url: z.string().nullable(),
  source: z.string().nullable(),
  status: z.string(),
  outreach_status: z.string(),
  resume_id: z.string().nullable(),
  resume_name: z.string().nullable(),
  notes: z.string().nullable(),
  applied_at: z.string().nullable(),
  next_step: z.string().nullable(),
  next_step_at: z.string().nullable(),
  status_changed_at: z.string().nullable(),
  match_score: z.number().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Application = z.infer<typeof applicationSchema>;

export const applicationDetailSchema = applicationSchema.extend({
  history: z.array(
    z.object({
      from_status: z.string().nullable(),
      to_status: z.string(),
      note: z.string().nullable(),
      created_at: z.string(),
    }),
  ),
});
export type ApplicationDetail = z.infer<typeof applicationDetailSchema>;

export function useApplications() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["applications"],
    queryFn: () => apiFetch("/api/v1/applications", z.array(applicationSchema)),
    enabled: signedIn,
  });
}

export function useApplication(id: string | null) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["application", id],
    queryFn: () => apiFetch(`/api/v1/applications/${id}`, applicationDetailSchema),
    enabled: signedIn && Boolean(id),
  });
}

export function useApplicationMutations() {
  const client = useQueryClient();
  const refresh = (detail?: ApplicationDetail) => {
    if (detail) client.setQueryData(["application", detail.id], detail);
    void client.invalidateQueries({ queryKey: ["applications"] });
    void client.invalidateQueries({ queryKey: ["opportunities"] });
    void client.invalidateQueries({ queryKey: ["listings"] });
    void client.invalidateQueries({ queryKey: ["summary"] });
  };
  return {
    create: useMutation({
      mutationFn: (body: { listing_id?: string; opportunity_id?: string; status?: string }) =>
        apiSend("/api/v1/applications", applicationDetailSchema, "POST", body),
      onSuccess: refresh,
    }),
    update: useMutation({
      mutationFn: ({ id, ...body }: { id: string } & Record<string, unknown>) =>
        apiSend(`/api/v1/applications/${id}`, applicationDetailSchema, "PATCH", body),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (id: string) => apiSend(`/api/v1/applications/${id}`, z.null(), "DELETE"),
      onSuccess: () => refresh(),
    }),
  };
}

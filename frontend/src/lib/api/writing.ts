"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";

import { apiFetch, apiSend } from "@/lib/api/client";

const issueSchema = z.object({
  code: z.string(),
  severity: z.enum(["error", "warning"]),
  message: z.string(),
});
export const qualitySchema = z
  .object({
    score: z.number(),
    words: z.number(),
    issues: z.array(issueSchema),
  })
  .partial()
  .transform((q) => ({ score: q.score ?? null, words: q.words ?? 0, issues: q.issues ?? [] }));
export type Quality = z.infer<typeof qualitySchema>;
const factSchema = z.object({ id: z.string(), text: z.string() });

export const draftSchema = z.object({
  id: z.string(),
  kind: z.string(),
  status: z.string(),
  subject: z.string(),
  body: z.string(),
  version: z.number(),
  approved_at: z.string().nullable(),
  approved_version: z.number().nullable(),
  rejected_reason: z.string().nullable(),
  contact_id: z.string(),
  contact_name: z.string(),
  contact_email: z.string().nullable(),
  contact_email_status: z.string(),
  contact_do_not_contact: z.boolean(),
  company_name: z.string().nullable(),
  opportunity_id: z.string().nullable(),
  opportunity_title: z.string().nullable(),
  resume_id: z.string().nullable(),
  template_key: z.string().nullable(),
  ai_model: z.string().nullable(),
  subject_options: z.array(z.string()),
  short_version: z.string().nullable(),
  formal_version: z.string().nullable(),
  explanation: z.string().nullable(),
  facts_used: z.array(factSchema),
  quality: qualitySchema,
  send_blockers: z.array(z.string()),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Draft = z.infer<typeof draftSchema>;
export const draftDetailSchema = draftSchema.extend({
  reviews: z.array(
    z.object({
      action: z.string(),
      version: z.number(),
      content_sha256: z.string(),
      note: z.string().nullable(),
      created_at: z.string(),
    }),
  ),
});
export type DraftDetail = z.infer<typeof draftDetailSchema>;

export const DRAFT_STATUS_LABELS: Record<string, string> = {
  draft: "Draft",
  pending_review: "Waiting for review",
  approved: "Approved",
  rejected: "Rejected",
  sending: "Sending",
  sent: "Sent",
  failed: "Failed",
  cancelled: "Cancelled",
};

export const PURPOSES = [
  { value: "internship_inquiry", label: "Ask about internships" },
  { value: "job_application", label: "Follow up on an application" },
  { value: "referral_request", label: "Ask for a referral" },
  { value: "networking", label: "Introduce yourself" },
  { value: "informational_interview", label: "Ask for a short chat" },
];
export const TONES = [
  { value: "professional", label: "Professional" },
  { value: "friendly", label: "Friendly" },
  { value: "concise", label: "Concise" },
];

export function useWritingStatus() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["writing-status"],
    queryFn: () => apiFetch("/api/v1/writing/status", z.object({ ai_configured: z.boolean() })),
    enabled: signedIn,
    staleTime: 300_000,
  });
}

export function useDrafts(status: string[] = []) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["drafts", status],
    queryFn: () =>
      apiFetch(
        `/api/v1/email-drafts?${status.map((s) => `status=${s}`).join("&")}`,
        z.array(draftSchema),
      ),
    enabled: signedIn,
  });
}

export function useReviewQueue() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["drafts", "review-queue"],
    queryFn: () => apiFetch("/api/v1/review-queue", z.array(draftSchema)),
    enabled: signedIn,
  });
}

export function useDraft(id: string | null) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["draft", id],
    queryFn: () => apiFetch(`/api/v1/email-drafts/${id}`, draftDetailSchema),
    enabled: signedIn && Boolean(id),
  });
}

export function useDraftMutations() {
  const client = useQueryClient();
  const done = (draft?: DraftDetail) => {
    if (draft) client.setQueryData(["draft", draft.id], draft);
    void client.invalidateQueries({ queryKey: ["drafts"] });
  };
  const useAction = (name: string) =>
    useMutation({
      mutationFn: ({ id, ...body }: { id: string } & Record<string, unknown>) =>
        apiSend(
          `/api/v1/email-drafts/${id}/${name}`,
          draftDetailSchema,
          "POST",
          Object.keys(body).length ? body : undefined,
        ),
      onSuccess: done,
    });
  return {
    generate: useMutation({
      mutationFn: (body: Record<string, unknown>) =>
        apiSend("/api/v1/email-drafts/generate", draftDetailSchema, "POST", body),
      onSuccess: done,
    }),
    edit: useMutation({
      mutationFn: ({ id, ...body }: { id: string; subject?: string; body?: string }) =>
        apiSend(`/api/v1/email-drafts/${id}`, draftDetailSchema, "PATCH", body),
      onSuccess: done,
    }),
    variant: useAction("variant"),
    submit: useAction("submit"),
    approve: useAction("approve"),
    reject: useAction("reject"),
    withdraw: useAction("withdraw"),
    cancel: useAction("cancel"),
    remove: useMutation({
      mutationFn: (id: string) => apiSend(`/api/v1/email-drafts/${id}`, z.null(), "DELETE"),
      onSuccess: () => done(),
    }),
  };
}

// ---- cover letters ----

export const letterSchema = z.object({
  id: z.string(),
  title: z.string(),
  company_name: z.string().nullable(),
  role_title: z.string().nullable(),
  opportunity_id: z.string().nullable(),
  resume_id: z.string().nullable(),
  body: z.string(),
  status: z.string(),
  version: z.number(),
  ai_model: z.string().nullable(),
  explanation: z.string().nullable(),
  facts_used: z.array(factSchema),
  quality: qualitySchema,
  has_pdf: z.boolean(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Letter = z.infer<typeof letterSchema>;
export const letterDetailSchema = letterSchema.extend({
  versions: z.array(
    z.object({
      version: z.number(),
      body: z.string(),
      note: z.string().nullable(),
      has_pdf: z.boolean(),
      created_at: z.string(),
    }),
  ),
});
export type LetterDetail = z.infer<typeof letterDetailSchema>;

export function useLetters() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["letters"],
    queryFn: () => apiFetch("/api/v1/cover-letters", z.array(letterSchema)),
    enabled: signedIn,
  });
}

export function useLetter(id: string | null) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["letter", id],
    queryFn: () => apiFetch(`/api/v1/cover-letters/${id}`, letterDetailSchema),
    enabled: signedIn && Boolean(id),
  });
}

export function useLetterMutations() {
  const client = useQueryClient();
  const done = (letter?: LetterDetail) => {
    if (letter) client.setQueryData(["letter", letter.id], letter);
    void client.invalidateQueries({ queryKey: ["letters"] });
  };
  return {
    generate: useMutation({
      mutationFn: (body: Record<string, unknown>) =>
        apiSend("/api/v1/cover-letters/generate", letterDetailSchema, "POST", body),
      onSuccess: done,
    }),
    create: useMutation({
      mutationFn: (body: Record<string, unknown>) =>
        apiSend("/api/v1/cover-letters", letterDetailSchema, "POST", body),
      onSuccess: done,
    }),
    update: useMutation({
      mutationFn: ({ id, ...body }: { id: string } & Record<string, unknown>) =>
        apiSend(`/api/v1/cover-letters/${id}`, letterDetailSchema, "PATCH", body),
      onSuccess: done,
    }),
    restore: useMutation({
      mutationFn: ({ id, version }: { id: string; version: number }) =>
        apiSend(`/api/v1/cover-letters/${id}/restore/${version}`, letterDetailSchema, "POST"),
      onSuccess: done,
    }),
    exportPdf: useMutation({
      mutationFn: (id: string) =>
        apiSend(`/api/v1/cover-letters/${id}/pdf`, letterDetailSchema, "POST"),
      onSuccess: done,
    }),
    download: useMutation({
      mutationFn: ({ id, version }: { id: string; version?: number }) =>
        apiFetch(
          `/api/v1/cover-letters/${id}/download${version ? `?version=${version}` : ""}`,
          z.object({ url: z.string() }),
        ),
    }),
    remove: useMutation({
      mutationFn: (id: string) => apiSend(`/api/v1/cover-letters/${id}`, z.null(), "DELETE"),
      onSuccess: () => done(),
    }),
  };
}

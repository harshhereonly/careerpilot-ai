"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";

import { apiFetch, apiSend } from "@/lib/api/client";
import { draftDetailSchema } from "@/lib/api/writing";

export const gmailStatusSchema = z.object({
  configured: z.boolean(),
  status: z.string(),
  email: z.string().nullable(),
  scopes: z.array(z.string()),
  last_synced_at: z.string().nullable(),
  sent_today: z.number(),
  daily_limit: z.number(),
  hard_cap: z.number(),
  sending_paused: z.boolean(),
  follow_up_delay_days: z.number(),
  max_follow_ups: z.number(),
});
export type GmailStatus = z.infer<typeof gmailStatusSchema>;

export const CLASSIFICATIONS: Record<string, string> = {
  positive: "Positive",
  negative: "Not interested",
  out_of_office: "Out of office",
  referral: "Referral",
  unsubscribe: "Unsubscribe",
  bounce: "Bounced",
  other: "Other",
};

export const CANCEL_REASONS: Record<string, string> = {
  reply: "they replied",
  rejection: "they declined",
  unsubscribe: "they asked not to be contacted",
  bounce: "the email bounced",
  do_not_contact: "Do Not Contact",
  limit: "follow-up limit reached",
};

const conversationSchema = z.object({
  id: z.string(),
  contact_id: z.string(),
  contact_name: z.string(),
  contact_email: z.string().nullable(),
  subject: z.string().nullable(),
  status: z.string(),
  last_message_at: z.string().nullable(),
  message_count: z.number(),
  last_classification: z.string().nullable(),
  next_follow_up_at: z.string().nullable(),
});
export type Conversation = z.infer<typeof conversationSchema>;

const messageSchema = z.object({
  id: z.string(),
  direction: z.enum(["inbound", "outbound"]),
  from_address: z.string(),
  to_addresses: z.array(z.string()),
  subject: z.string().nullable(),
  body_text: z.string().nullable(),
  sent_at: z.string().nullable(),
  classification: z.string().nullable(),
  classification_confidence: z.number().nullable(),
});

const followUpSchema = z.object({
  sequence: z.number(),
  due_at: z.string(),
  status: z.string(),
  cancel_reason: z.string().nullable(),
  draft_id: z.string().nullable(),
});

const conversationDetailSchema = conversationSchema.extend({
  messages: z.array(messageSchema),
  follow_ups: z.array(followUpSchema),
});
export type ConversationDetail = z.infer<typeof conversationDetailSchema>;

const followUpRowSchema = followUpSchema.extend({
  id: z.string(),
  conversation_id: z.string(),
  contact_name: z.string(),
});

const countsSchema = z.record(z.string(), z.number());

export function useGmailStatus() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["gmail-status"],
    queryFn: () => apiFetch("/api/v1/gmail/status", gmailStatusSchema),
    enabled: signedIn,
  });
}

export function useConversations(status = "") {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["conversations", status],
    queryFn: () =>
      apiFetch(
        `/api/v1/conversations${status ? `?status=${status}` : ""}`,
        z.array(conversationSchema),
      ),
    enabled: signedIn,
  });
}

export function useConversation(id: string | null) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["conversation", id],
    queryFn: () => apiFetch(`/api/v1/conversations/${id}`, conversationDetailSchema),
    enabled: signedIn && Boolean(id),
  });
}

export function useFollowUps() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["follow-ups"],
    queryFn: () => apiFetch("/api/v1/follow-ups", z.array(followUpRowSchema)),
    enabled: signedIn,
  });
}

export function useGmailMutations() {
  const client = useQueryClient();
  const setStatus = (status: GmailStatus) => client.setQueryData(["gmail-status"], status);
  const refreshAll = () => {
    for (const key of ["gmail-status", "conversations", "conversation", "follow-ups", "drafts"]) {
      void client.invalidateQueries({ queryKey: [key] });
    }
  };
  return {
    connect: useMutation({
      mutationFn: () =>
        apiSend("/api/v1/gmail/connect", z.object({ authorization_url: z.string().url() }), "POST"),
      onSuccess: ({ authorization_url }) => window.location.assign(authorization_url),
    }),
    disconnect: useMutation({
      mutationFn: () => apiSend("/api/v1/gmail/disconnect", gmailStatusSchema, "POST"),
      onSuccess: setStatus,
    }),
    settings: useMutation({
      mutationFn: (body: Partial<GmailStatus> & { daily_send_limit?: number }) =>
        apiSend("/api/v1/gmail/settings", gmailStatusSchema, "PUT", body),
      onSuccess: setStatus,
    }),
    sync: useMutation({
      mutationFn: () => apiSend("/api/v1/gmail/sync", countsSchema, "POST"),
      onSuccess: refreshAll,
    }),
    prepare: useMutation({
      mutationFn: () => apiSend("/api/v1/follow-ups/prepare", countsSchema, "POST"),
      onSuccess: refreshAll,
    }),
    send: useMutation({
      mutationFn: ({ id, version }: { id: string; version: number }) =>
        apiSend(`/api/v1/email-drafts/${id}/send`, draftDetailSchema, "POST", { version }),
      onSuccess: (draft) => {
        client.setQueryData(["draft", draft.id], draft);
        refreshAll();
      },
    }),
    reclassify: useMutation({
      mutationFn: ({ id, classification }: { id: string; classification: string }) =>
        apiSend(`/api/v1/messages/${id}/classification`, messageSchema, "PUT", {
          classification,
        }),
      onSuccess: refreshAll,
    }),
  };
}

"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";

import { apiFetch, apiSend, apiUpload, query } from "@/lib/api/client";

export const EMAIL_STATUS_LABELS: Record<string, string> = {
  verified: "Verified",
  likely_valid: "Likely valid",
  unverified: "Unverified",
  invalid: "Invalid",
  unknown: "Unknown",
};

export const CONTACT_STATUS_LABELS: Record<string, string> = {
  new: "New",
  queued: "Queued",
  contacted: "Contacted",
  replied: "Replied",
  bounced: "Bounced",
  do_not_contact: "Do not contact",
  archived: "Archived",
};

const duplicateSchema = z.object({
  id: z.string(),
  full_name: z.string(),
  email: z.string().nullable(),
  company_name: z.string().nullable(),
  reason: z.string(),
});

export const contactSchema = z.object({
  id: z.string(),
  full_name: z.string(),
  first_name: z.string().nullable(),
  last_name: z.string().nullable(),
  title: z.string().nullable(),
  email: z.string().nullable(),
  email_status: z.string(),
  email_source: z.string().nullable(),
  company_id: z.string().nullable(),
  company_name: z.string().nullable(),
  company_domain: z.string().nullable(),
  profile_url: z.string().nullable(),
  phone: z.string().nullable(),
  notes: z.string().nullable(),
  tags: z.array(z.string()),
  status: z.string(),
  do_not_contact: z.boolean(),
  do_not_contact_reason: z.string().nullable(),
  last_contacted_at: z.string().nullable(),
  sources: z.array(z.string()),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Contact = z.infer<typeof contactSchema>;
const contactCreatedSchema = contactSchema.extend({
  possible_duplicates: z.array(duplicateSchema),
});
export type ContactCreated = z.infer<typeof contactCreatedSchema>;

export const companySchema = z.object({
  id: z.string(),
  name: z.string(),
  domain: z.string().nullable(),
  website: z.string().nullable(),
  industry: z.string().nullable(),
  size: z.string().nullable(),
  location: z.string().nullable(),
  description: z.string().nullable(),
  notes: z.string().nullable(),
  last_researched_at: z.string().nullable(),
  contact_count: z.number(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Company = z.infer<typeof companySchema>;

const importSchema = z.object({
  dry_run: z.boolean(),
  batch_id: z.string().nullable(),
  columns: z.record(z.string(), z.string()),
  total: z.number(),
  created: z.number(),
  duplicates: z.number(),
  invalid: z.number(),
  suppressed: z.number(),
  rows: z.array(
    z.object({
      row: z.number(),
      outcome: z.enum(["new", "duplicate", "invalid", "suppressed"]),
      full_name: z.string().nullable(),
      email: z.string().nullable(),
      company_name: z.string().nullable(),
      message: z.string().nullable(),
      contact_id: z.string().nullable(),
    }),
  ),
});
export type ImportResult = z.infer<typeof importSchema>;

const suppressionSchema = z.object({
  id: z.string(),
  email: z.string().nullable(),
  domain: z.string().nullable(),
  reason: z.string(),
  note: z.string().nullable(),
  created_at: z.string(),
});

export type ContactFilters = {
  q?: string;
  status?: string;
  company_id?: string;
  email_status?: string;
  tag?: string;
};

export function useContacts(filters: ContactFilters = {}) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["contacts", filters],
    queryFn: () => apiFetch(`/api/v1/contacts${query(filters)}`, z.array(contactSchema)),
    enabled: signedIn,
  });
}

export function useContact(id: string | null) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["contact", id],
    queryFn: () => apiFetch(`/api/v1/contacts/${id}`, contactCreatedSchema),
    enabled: signedIn && Boolean(id),
  });
}

export function useCompanies(q?: string) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["companies", q ?? ""],
    queryFn: () => apiFetch(`/api/v1/companies${query({ q })}`, z.array(companySchema)),
    enabled: signedIn,
  });
}

export function useSuppression() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["suppression"],
    queryFn: () => apiFetch("/api/v1/suppression", z.array(suppressionSchema)),
    enabled: signedIn,
  });
}

function useRefresh() {
  const client = useQueryClient();
  return () => {
    for (const key of [
      "contacts",
      "contact",
      "companies",
      "company",
      "suppression",
      "email-discovery",
    ]) {
      void client.invalidateQueries({ queryKey: [key] });
    }
  };
}

export function useContactMutations() {
  const refresh = useRefresh();
  return {
    create: useMutation({
      mutationFn: (body: Record<string, unknown>) =>
        apiSend("/api/v1/contacts", contactCreatedSchema, "POST", body),
      onSuccess: refresh,
    }),
    update: useMutation({
      mutationFn: ({ id, ...body }: { id: string } & Record<string, unknown>) =>
        apiSend(`/api/v1/contacts/${id}`, contactSchema, "PATCH", body),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (id: string) => apiSend(`/api/v1/contacts/${id}`, z.null(), "DELETE"),
      onSuccess: refresh,
    }),
    doNotContact: useMutation({
      mutationFn: ({ id, reason, note }: { id: string; reason: string; note?: string }) =>
        apiSend(`/api/v1/contacts/${id}/do-not-contact`, contactSchema, "PUT", { reason, note }),
      onSuccess: refresh,
    }),
    allow: useMutation({
      mutationFn: (id: string) =>
        apiSend(`/api/v1/contacts/${id}/do-not-contact`, contactSchema, "DELETE"),
      onSuccess: refresh,
    }),
    importCsv: useMutation({
      mutationFn: ({ file, dryRun }: { file: File; dryRun: boolean }) => {
        const form = new FormData();
        form.append("file", file);
        form.append("confirm_permission", "true");
        form.append("dry_run", String(dryRun));
        return apiUpload("/api/v1/contacts/import", importSchema, form);
      },
      onSuccess: refresh,
    }),
    suppress: useMutation({
      mutationFn: (body: { email?: string; domain?: string; reason?: string; note?: string }) =>
        apiSend("/api/v1/suppression", suppressionSchema, "POST", body),
      onSuccess: refresh,
    }),
    unsuppress: useMutation({
      mutationFn: (id: string) => apiSend(`/api/v1/suppression/${id}`, z.null(), "DELETE"),
      onSuccess: refresh,
    }),
  };
}

export function useCompanyMutations() {
  const refresh = useRefresh();
  return {
    create: useMutation({
      mutationFn: (body: Record<string, unknown>) =>
        apiSend("/api/v1/companies", companySchema, "POST", body),
      onSuccess: refresh,
    }),
    update: useMutation({
      mutationFn: ({ id, ...body }: { id: string } & Record<string, unknown>) =>
        apiSend(`/api/v1/companies/${id}`, companySchema, "PATCH", body),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (id: string) => apiSend(`/api/v1/companies/${id}`, z.null(), "DELETE"),
      onSuccess: refresh,
    }),
  };
}

// ---- research ----

const sourceSchema = z.object({
  n: z.number(),
  title: z.string(),
  url: z.string(),
  domain: z.string().optional(),
  snippet: z.string(),
  published: z.string().nullable().optional(),
  retrieved_at: z.string(),
});
const citedSchema = z.object({ text: z.string(), sources: z.array(z.number()) });
export const researchSchema = z.object({
  id: z.string(),
  company_id: z.string(),
  provider: z.string(),
  query: z.string().nullable(),
  summary: z.string().nullable(),
  sources: z.array(sourceSchema),
  raw: z
    .object({
      facts: z.array(citedSchema).default([]),
      talking_points: z.array(citedSchema).default([]),
      model: z.string().nullable().optional(),
      ai_error: z.string().nullable().optional(),
    })
    .passthrough(),
  researched_at: z.string(),
});
export type Research = z.infer<typeof researchSchema>;

export function useResearchStatus() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["research-status"],
    queryFn: () =>
      apiFetch(
        "/api/v1/research/status",
        z.object({
          configured: z.boolean(),
          provider: z.string().nullable(),
          ai_summaries: z.boolean(),
        }),
      ),
    enabled: signedIn,
    staleTime: 300_000,
  });
}

export function useResearch(companyId: string | null) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["research", companyId],
    queryFn: () => apiFetch(`/api/v1/companies/${companyId}/research`, z.array(researchSchema)),
    enabled: signedIn && Boolean(companyId),
  });
}

export function useResearchMutations(companyId: string) {
  const client = useQueryClient();
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["research", companyId] });
    void client.invalidateQueries({ queryKey: ["companies"] });
  };
  return {
    run: useMutation({
      mutationFn: () => apiSend(`/api/v1/companies/${companyId}/research`, researchSchema, "POST"),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (id: string) => apiSend(`/api/v1/research/${id}`, z.null(), "DELETE"),
      onSuccess: refresh,
    }),
  };
}

// ---- email discovery ----

const candidateSchema = z.object({
  email: z.string(),
  first_name: z.string().nullable(),
  last_name: z.string().nullable(),
  position: z.string().nullable(),
  confidence: z.number().nullable(),
  status: z.string(),
  source_count: z.number(),
  existing_contact_id: z.string().nullable(),
  suppressed: z.boolean(),
});
export type Candidate = z.infer<typeof candidateSchema>;

export function useDiscoveryUsage() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: ["email-discovery", "status"],
    queryFn: () =>
      apiFetch(
        "/api/v1/email-discovery/status",
        z.object({
          configured: z.boolean(),
          provider: z.string().nullable(),
          daily_limit: z.number(),
          used_today: z.number(),
          usage: z.record(z.string(), z.object({ today: z.number(), last_30_days: z.number() })),
        }),
      ),
    enabled: signedIn,
  });
}

export function useEmailDiscovery() {
  const refresh = useRefresh();
  return {
    domainSearch: useMutation({
      mutationFn: (body: { domain?: string; company_id?: string; limit?: number }) =>
        apiSend(
          "/api/v1/email-discovery/domain-search",
          z.object({
            domain: z.string(),
            organization: z.string().nullable(),
            company_id: z.string().nullable(),
            candidates: z.array(candidateSchema),
          }),
          "POST",
          body,
        ),
      onSuccess: refresh,
    }),
    find: useMutation({
      mutationFn: (body: { contact_id: string }) =>
        apiSend(
          "/api/v1/email-discovery/find",
          z.object({
            found: z.boolean(),
            candidate: candidateSchema.nullable(),
            contact_id: z.string().nullable(),
            saved_to_contact: z.boolean(),
          }),
          "POST",
          body,
        ),
      onSuccess: refresh,
    }),
    verify: useMutation({
      mutationFn: (contactId: string) =>
        apiSend(
          "/api/v1/email-discovery/verify",
          z.object({
            id: z.string(),
            contact_id: z.string(),
            email: z.string(),
            provider: z.string(),
            status: z.string(),
            score: z.number().nullable(),
            verified_at: z.string(),
          }),
          "POST",
          { contact_id: contactId },
        ),
      onSuccess: refresh,
    }),
    save: useMutation({
      mutationFn: (body: {
        company_id?: string | null;
        domain?: string;
        candidates: Record<string, unknown>[];
      }) =>
        apiSend(
          "/api/v1/email-discovery/save",
          z.object({ created: z.array(z.string()), skipped: z.array(z.string()) }),
          "POST",
          body,
        ),
      onSuccess: refresh,
    }),
  };
}

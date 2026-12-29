"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";

import { apiFetch, apiSend, apiUpload } from "@/lib/api/client";
import { bundleSchema } from "@/lib/api/profile";

export const resumeSchema = z.object({
  id: z.string(),
  name: z.string(),
  tags: z.array(z.string()),
  is_default: z.boolean(),
  version: z.number(),
  original_filename: z.string().nullable(),
  mime_type: z.string().nullable(),
  size_bytes: z.number().nullable(),
  parse_status: z.enum(["pending", "parsed", "failed"]),
  parse_error: z.string().nullable(),
  skills: z.array(z.string()),
  completeness: z.number().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Resume = z.infer<typeof resumeSchema>;

const analysisSchema = z
  .object({
    method: z.string().optional(),
    completeness: z.number().optional(),
    strengths: z.array(z.string()).optional(),
    suggestions: z.array(z.string()).optional(),
    note: z.string().optional(),
    ai_status: z.string().optional(),
    ai_error: z.string().optional(),
    ai_provider: z.string().optional(),
    ai: z
      .object({
        summary: z.string().nullish(),
        strengths: z.array(z.string()).nullish(),
        improvements: z.array(z.string()).nullish(),
        suitable_roles: z.array(z.string()).nullish(),
        keywords_to_consider: z.array(z.string()).nullish(),
      })
      .nullish(),
  })
  .passthrough();

export const resumeDetailSchema = resumeSchema.extend({
  parsed_text: z.string().nullable(),
  parsed_data: z.record(z.string(), z.unknown()),
  analysis: analysisSchema,
  analyzed_at: z.string().nullable(),
  versions: z.array(
    z.object({
      version: z.number(),
      original_filename: z.string(),
      mime_type: z.string(),
      size_bytes: z.number(),
      created_at: z.string(),
    }),
  ),
});
export type ResumeDetail = z.infer<typeof resumeDetailSchema>;

export const factSchema = z.object({
  id: z.string(),
  category: z.string(),
  fact: z.string(),
  source: z.string().nullable(),
  verified: z.boolean(),
  resume_id: z.string().nullable(),
  created_at: z.string(),
});
export type Fact = z.infer<typeof factSchema>;

const keys = {
  list: ["resumes"] as const,
  one: (id: string) => ["resumes", id] as const,
  facts: ["facts"] as const,
};

export function useResumes() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: keys.list,
    queryFn: () => apiFetch("/api/v1/resumes", z.array(resumeSchema)),
    enabled: signedIn,
  });
}

export function useResume(id: string | null) {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: keys.one(id ?? ""),
    queryFn: () => apiFetch(`/api/v1/resumes/${id}`, resumeDetailSchema),
    enabled: signedIn && Boolean(id),
  });
}

function useInvalidate() {
  const client = useQueryClient();
  return (detail?: ResumeDetail) => {
    if (detail) client.setQueryData(keys.one(detail.id), detail);
    void client.invalidateQueries({ queryKey: keys.list, exact: true });
  };
}

export function useUploadResume() {
  const done = useInvalidate();
  return useMutation({
    mutationFn: ({ file, onProgress }: { file: File; onProgress: (f: number) => void }) => {
      const form = new FormData();
      form.append("file", file);
      return apiUpload("/api/v1/resumes", resumeDetailSchema, form, onProgress);
    },
    onSuccess: done,
  });
}

export function useReplaceResume() {
  const done = useInvalidate();
  return useMutation({
    mutationFn: ({
      id,
      file,
      onProgress,
    }: {
      id: string;
      file: File;
      onProgress: (f: number) => void;
    }) => {
      const form = new FormData();
      form.append("file", file);
      return apiUpload(`/api/v1/resumes/${id}/versions`, resumeDetailSchema, form, onProgress);
    },
    onSuccess: done,
  });
}

export function useUpdateResume() {
  const done = useInvalidate();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string; name?: string; tags?: string[] }) =>
      apiSend(`/api/v1/resumes/${id}`, resumeDetailSchema, "PATCH", body),
    onSuccess: done,
  });
}

export function useMakePrimary() {
  const done = useInvalidate();
  return useMutation({
    mutationFn: (id: string) =>
      apiSend(`/api/v1/resumes/${id}/primary`, resumeDetailSchema, "POST"),
    onSuccess: done,
  });
}

export function useAnalyzeResume() {
  const done = useInvalidate();
  return useMutation({
    mutationFn: (id: string) =>
      apiSend(`/api/v1/resumes/${id}/analyze`, resumeDetailSchema, "POST"),
    onSuccess: done,
  });
}

export function useDeleteResume() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiSend(`/api/v1/resumes/${id}`, z.null(), "DELETE"),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.list }),
  });
}

export async function openDownload(id: string, version?: number) {
  const suffix = version ? `?version=${version}` : "";
  const { url } = await apiFetch(
    `/api/v1/resumes/${id}/download${suffix}`,
    z.object({ url: z.string(), expires_in: z.number(), filename: z.string() }),
  );
  window.open(url, "_blank", "noopener,noreferrer");
}

export function useSuggestFacts() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiSend(
        `/api/v1/resumes/${id}/facts`,
        z.object({ created: z.number(), facts: z.array(factSchema) }),
        "POST",
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.facts }),
  });
}

export function useImportSkills() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiSend(`/api/v1/profile/skills/import/${id}`, bundleSchema, "POST"),
    onSuccess: (data) => client.setQueryData(["profile"], data),
  });
}

export function useFacts() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: keys.facts,
    queryFn: () => apiFetch("/api/v1/profile/facts", z.array(factSchema)),
    enabled: signedIn,
  });
}

export function useFactMutations() {
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: keys.facts });
  return {
    add: useMutation({
      mutationFn: (body: { category: string; fact: string }) =>
        apiSend("/api/v1/profile/facts", factSchema, "POST", body),
      onSuccess: refresh,
    }),
    edit: useMutation({
      mutationFn: ({
        id,
        ...body
      }: {
        id: string;
        verified?: boolean;
        fact?: string;
        category?: string;
      }) => apiSend(`/api/v1/profile/facts/${id}`, factSchema, "PATCH", body),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (id: string) => apiSend(`/api/v1/profile/facts/${id}`, z.null(), "DELETE"),
      onSuccess: refresh,
    }),
  };
}

export const ACCEPTED_TYPES =
  ".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document";

/** Client-side pre-check; the server decides from the file's bytes. */
export function checkFile(file: File, maxBytes = 5 * 1024 * 1024): string | null {
  const name = file.name.toLowerCase();
  if (!name.endsWith(".pdf") && !name.endsWith(".docx"))
    return "Only PDF and Word (.docx) files are accepted.";
  if (file.size > maxBytes) return `Files can be at most ${Math.round(maxBytes / 1024 / 1024)} MB.`;
  if (file.size === 0) return "The file is empty.";
  return null;
}

export function formatBytes(bytes: number | null): string {
  if (bytes === null) return "–";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

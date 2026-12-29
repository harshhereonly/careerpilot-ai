"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";

import { apiFetch, apiSend } from "@/lib/api/client";

const educationSchema = z.object({
  institution: z.string(),
  degree: z.string().nullable().optional(),
  field: z.string().nullable().optional(),
  start_year: z.number().nullable().optional(),
  end_year: z.number().nullable().optional(),
  grade: z.string().nullable().optional(),
});
export type Education = z.infer<typeof educationSchema>;

export const profileSchema = z.object({
  full_name: z.string().nullable(),
  headline: z.string().nullable(),
  summary: z.string().nullable(),
  phone: z.string().nullable(),
  location: z.string().nullable(),
  school: z.string().nullable(),
  degree: z.string().nullable(),
  specialization: z.string().nullable(),
  graduation_year: z.number().nullable(),
  education: z.array(educationSchema),
  skills: z.array(z.string()),
  programming_languages: z.array(z.string()),
  frameworks: z.array(z.string()),
  tools: z.array(z.string()),
  links: z.record(z.string(), z.string()),
  onboarding_completed_at: z.string().nullable(),
});
export type Profile = z.infer<typeof profileSchema>;
export type ProfileInput = Omit<Profile, "onboarding_completed_at">;

export const preferencesSchema = z.object({
  job_roles: z.array(z.string()),
  internship_roles: z.array(z.string()),
  industries: z.array(z.string()),
  companies: z.array(z.string()),
  locations: z.array(z.string()),
  work_modes: z.array(z.enum(["remote", "hybrid", "onsite"])),
  employment_types: z.array(z.enum(["internship", "full_time", "part_time", "contract"])),
  experience_level: z.enum(["fresher", "entry", "mid", "senior"]).nullable(),
  internship_duration_min_months: z.number().nullable(),
  internship_duration_max_months: z.number().nullable(),
  expected_stipend_min: z.number().nullable(),
  expected_salary_min: z.number().nullable(),
  currency: z.string().nullable(),
});
export type Preferences = z.infer<typeof preferencesSchema>;

export const bundleSchema = z.object({
  profile: profileSchema,
  preferences: preferencesSchema,
  onboarding_complete: z.boolean(),
  missing: z.array(z.string()),
});
export type ProfileBundle = z.infer<typeof bundleSchema>;

export const EMPTY_BUNDLE: ProfileBundle = {
  profile: {
    full_name: null,
    headline: null,
    summary: null,
    phone: null,
    location: null,
    school: null,
    degree: null,
    specialization: null,
    graduation_year: null,
    education: [],
    skills: [],
    programming_languages: [],
    frameworks: [],
    tools: [],
    links: {},
    onboarding_completed_at: null,
  },
  preferences: {
    job_roles: [],
    internship_roles: [],
    industries: [],
    companies: [],
    locations: [],
    work_modes: [],
    employment_types: [],
    experience_level: null,
    internship_duration_min_months: null,
    internship_duration_max_months: null,
    expected_stipend_min: null,
    expected_salary_min: null,
    currency: null,
  },
  onboarding_complete: false,
  missing: [],
};

const key = ["profile"] as const;

export function useProfile() {
  const signedIn = useSignedIn();
  return useQuery({
    queryKey: key,
    queryFn: () => apiFetch("/api/v1/profile", bundleSchema),
    enabled: signedIn,
  });
}

function useSave<T>(path: string, method: "PUT" | "POST") {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: T) => apiSend(path, bundleSchema, method, body),
    onSuccess: (data) => client.setQueryData(key, data),
  });
}

export const useSaveProfile = () => useSave<ProfileInput>("/api/v1/profile", "PUT");
export const useSavePreferences = () => useSave<Preferences>("/api/v1/profile/preferences", "PUT");
export const useCompleteOnboarding = () =>
  useSave<undefined>("/api/v1/profile/onboarding/complete", "POST");

export function toProfileInput(profile: Profile): ProfileInput {
  const rest: Partial<Profile> = { ...profile };
  delete rest.onboarding_completed_at;
  return rest as ProfileInput;
}

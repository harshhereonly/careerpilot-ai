"use client";

import {
  ChoiceChips,
  FormSection,
  SelectField,
  TextField,
  toNumberOrNull,
} from "@/components/forms/fields";
import { TagInput } from "@/components/forms/tag-input";
import type { Preferences } from "@/lib/api/profile";

export const WORK_MODE_OPTIONS = [
  { value: "remote", label: "Remote" },
  { value: "hybrid", label: "Hybrid" },
  { value: "onsite", label: "On-site" },
];
export const EMPLOYMENT_OPTIONS = [
  { value: "internship", label: "Internship" },
  { value: "full_time", label: "Full-time" },
  { value: "part_time", label: "Part-time" },
  { value: "contract", label: "Contract" },
];
const EXPERIENCE_OPTIONS = [
  { value: "fresher", label: "Fresher" },
  { value: "entry", label: "Entry level (0–2 years)" },
  { value: "mid", label: "Mid level (2–5 years)" },
  { value: "senior", label: "Senior (5+ years)" },
];

export function PreferencesForm({
  value,
  onChange,
}: {
  value: Preferences;
  onChange: (next: Preferences) => void;
}) {
  const set = <K extends keyof Preferences>(name: K, next: Preferences[K]) =>
    onChange({ ...value, [name]: next });
  const wantsInternship = value.employment_types.includes("internship");

  return (
    <div className="grid gap-8">
      <FormSection title="What you are looking for">
        <ChoiceChips
          label="Opportunity types"
          options={EMPLOYMENT_OPTIONS}
          value={value.employment_types}
          onChange={(v) => set("employment_types", v as Preferences["employment_types"])}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <TagInput
            label="Internship roles"
            value={value.internship_roles}
            onChange={(v) => set("internship_roles", v)}
            placeholder="Backend intern, ML intern…"
          />
          <TagInput
            label="Job roles"
            value={value.job_roles}
            onChange={(v) => set("job_roles", v)}
            placeholder="Software engineer, data analyst…"
          />
          <TagInput
            label="Industries"
            value={value.industries}
            onChange={(v) => set("industries", v)}
            placeholder="Fintech, healthcare…"
          />
          <TagInput
            label="Companies you would like to work at"
            value={value.companies}
            onChange={(v) => set("companies", v)}
          />
        </div>
        <SelectField
          label="Experience level"
          value={value.experience_level ?? ""}
          options={EXPERIENCE_OPTIONS}
          onChange={(v) => set("experience_level", (v || null) as Preferences["experience_level"])}
          className="sm:max-w-xs"
        />
      </FormSection>

      <FormSection title="Where">
        <ChoiceChips
          label="Work modes"
          options={WORK_MODE_OPTIONS}
          value={value.work_modes}
          onChange={(v) => set("work_modes", v as Preferences["work_modes"])}
        />
        <TagInput
          label="Preferred locations"
          value={value.locations}
          onChange={(v) => set("locations", v)}
          placeholder="Bengaluru, Berlin, anywhere in Europe…"
        />
      </FormSection>

      <FormSection
        title="Duration and pay"
        description="Used to filter and rank. Leave blank if it does not matter."
      >
        <div className="grid gap-4 sm:grid-cols-3">
          {wantsInternship ? (
            <>
              <TextField
                label="Internship length, min (months)"
                type="number"
                value={value.internship_duration_min_months?.toString() ?? ""}
                onChange={(v) => set("internship_duration_min_months", toNumberOrNull(v))}
              />
              <TextField
                label="Internship length, max (months)"
                type="number"
                value={value.internship_duration_max_months?.toString() ?? ""}
                onChange={(v) => set("internship_duration_max_months", toNumberOrNull(v))}
              />
              <TextField
                label="Minimum monthly stipend"
                type="number"
                value={value.expected_stipend_min?.toString() ?? ""}
                onChange={(v) => set("expected_stipend_min", toNumberOrNull(v))}
              />
            </>
          ) : null}
          <TextField
            label="Minimum yearly salary"
            type="number"
            value={value.expected_salary_min?.toString() ?? ""}
            onChange={(v) => set("expected_salary_min", toNumberOrNull(v))}
          />
          <TextField
            label="Currency"
            value={value.currency ?? ""}
            placeholder="INR, USD, EUR"
            onChange={(v) => set("currency", v.trim() ? v.toUpperCase().slice(0, 3) : null)}
          />
        </div>
      </FormSection>
    </div>
  );
}

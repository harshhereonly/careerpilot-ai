"use client";

import { PlusIcon, Trash2Icon } from "lucide-react";

import { FormSection, TextAreaField, TextField, toNumberOrNull } from "@/components/forms/fields";
import { TagInput } from "@/components/forms/tag-input";
import { Button } from "@/components/ui/button";
import type { ProfileInput } from "@/lib/api/profile";

type Props = {
  value: ProfileInput;
  onChange: (next: ProfileInput) => void;
  section?: "about" | "skills";
};

export function ProfileForm({ value, onChange, section }: Props) {
  const set = <K extends keyof ProfileInput>(name: K, next: ProfileInput[K]) =>
    onChange({ ...value, [name]: next });
  const text = (name: keyof ProfileInput) => (value[name] as string | null) ?? "";
  const showAbout = section !== "skills";
  const showSkills = section !== "about";

  return (
    <div className="grid gap-8">
      {showAbout ? (
        <>
          <FormSection title="About you">
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField
                label="Full name"
                value={text("full_name")}
                onChange={(v) => set("full_name", v || null)}
              />
              <TextField
                label="Headline"
                value={text("headline")}
                placeholder="CS student, backend developer"
                onChange={(v) => set("headline", v || null)}
              />
              <TextField
                label="Phone"
                type="tel"
                value={text("phone")}
                onChange={(v) => set("phone", v || null)}
              />
              <TextField
                label="Location"
                value={text("location")}
                placeholder="City, country"
                onChange={(v) => set("location", v || null)}
              />
            </div>
            <TextAreaField
              label="Summary"
              value={text("summary")}
              onChange={(v) => set("summary", v || null)}
            />
          </FormSection>

          <FormSection title="Education" description="Your main degree, plus any other schooling.">
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField
                label="College or university"
                value={text("school")}
                onChange={(v) => set("school", v || null)}
              />
              <TextField
                label="Degree"
                value={text("degree")}
                placeholder="B.Tech, B.Sc, MCA…"
                onChange={(v) => set("degree", v || null)}
              />
              <TextField
                label="Specialization"
                value={text("specialization")}
                placeholder="Computer Science"
                onChange={(v) => set("specialization", v || null)}
              />
              <TextField
                label="Graduation year"
                type="number"
                value={value.graduation_year?.toString() ?? ""}
                onChange={(v) => set("graduation_year", toNumberOrNull(v))}
              />
            </div>
            {value.education.map((entry, index) => (
              <div
                key={index}
                className="grid gap-3 rounded-lg border p-3 sm:grid-cols-[1fr_1fr_6rem_6rem_auto] sm:items-end"
              >
                <TextField
                  label="Institution"
                  value={entry.institution}
                  onChange={(v) =>
                    set(
                      "education",
                      value.education.map((e, i) => (i === index ? { ...e, institution: v } : e)),
                    )
                  }
                />
                <TextField
                  label="Degree / field"
                  value={entry.degree ?? ""}
                  onChange={(v) =>
                    set(
                      "education",
                      value.education.map((e, i) =>
                        i === index ? { ...e, degree: v || null } : e,
                      ),
                    )
                  }
                />
                <TextField
                  label="From"
                  type="number"
                  value={entry.start_year?.toString() ?? ""}
                  onChange={(v) =>
                    set(
                      "education",
                      value.education.map((e, i) =>
                        i === index ? { ...e, start_year: toNumberOrNull(v) } : e,
                      ),
                    )
                  }
                />
                <TextField
                  label="To"
                  type="number"
                  value={entry.end_year?.toString() ?? ""}
                  onChange={(v) =>
                    set(
                      "education",
                      value.education.map((e, i) =>
                        i === index ? { ...e, end_year: toNumberOrNull(v) } : e,
                      ),
                    )
                  }
                />
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label="Remove education entry"
                  onClick={() =>
                    set(
                      "education",
                      value.education.filter((_, i) => i !== index),
                    )
                  }
                >
                  <Trash2Icon />
                </Button>
              </div>
            ))}
            <Button
              type="button"
              variant="outline"
              className="justify-self-start"
              disabled={value.education.length >= 10}
              onClick={() => set("education", [...value.education, { institution: "" }])}
            >
              <PlusIcon /> Add education
            </Button>
          </FormSection>
        </>
      ) : null}

      {showSkills ? (
        <FormSection
          title="Skills"
          description="Only list what you can back up. These are used for matching and for grounding AI drafts."
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <TagInput
              label="Technical skills"
              value={value.skills}
              onChange={(v) => set("skills", v)}
              placeholder="REST APIs, SQL, testing…"
            />
            <TagInput
              label="Programming languages"
              value={value.programming_languages}
              onChange={(v) => set("programming_languages", v)}
              placeholder="Python, TypeScript…"
            />
            <TagInput
              label="Frameworks and libraries"
              value={value.frameworks}
              onChange={(v) => set("frameworks", v)}
              placeholder="React, FastAPI…"
            />
            <TagInput
              label="Tools"
              value={value.tools}
              onChange={(v) => set("tools", v)}
              placeholder="Git, Docker…"
            />
          </div>
        </FormSection>
      ) : null}
    </div>
  );
}

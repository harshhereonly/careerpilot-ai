/** Builds the request body for POST /api/v1/contacts/capture from what the user typed. */

export type CaptureForm = {
  full_name: string;
  title: string;
  company_name: string;
  email: string;
  profile_url: string;
  notes: string;
  tags: string;
};

export const EMPTY_FORM: CaptureForm = { full_name: "", title: "", company_name: "", email: "", profile_url: "", notes: "", tags: "" };

export function toCaptureBody(form: CaptureForm): Record<string, unknown> {
  const body: Record<string, unknown> = { full_name: form.full_name.trim() };
  for (const key of ["title", "company_name", "email", "profile_url", "notes"] as const) {
    const value = form[key].trim();
    if (value) body[key] = value;
  }
  const tags = form.tags
    .split(",")
    .map((t) => t.trim())
    .filter(Boolean);
  if (tags.length) body.tags = [...new Set(tags)].slice(0, 20);
  return body;
}

export function validate(form: CaptureForm): string | null {
  if (!form.full_name.trim()) return "Enter the person's name.";
  if (form.email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) return "That email address does not look right.";
  if (form.profile_url.trim() && !/^https?:\/\//.test(form.profile_url.trim())) return "Profile links must start with https://";
  return null;
}

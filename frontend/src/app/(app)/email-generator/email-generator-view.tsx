"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { MailPlusIcon, SparklesIcon } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
  PreviewNotice,
} from "@/components/common/states";
import { SelectField, TextAreaField } from "@/components/forms/fields";
import { DraftEditor } from "@/components/writing/draft-editor";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { errorMessage } from "@/lib/api/client";
import { useContacts } from "@/lib/api/contacts";
import { useMyOpportunities } from "@/lib/api/opportunities";
import { useResumes } from "@/lib/api/resumes";
import {
  DRAFT_STATUS_LABELS,
  PURPOSES,
  TONES,
  useDraftMutations,
  useDrafts,
  useWritingStatus,
} from "@/lib/api/writing";

export function EmailGeneratorView() {
  const signedIn = useSignedIn();
  const params = useSearchParams();
  const router = useRouter();
  const open = params.get("draft");
  const setOpen = (id: string | null) =>
    router.replace(id ? `/email-generator?draft=${id}` : "/email-generator");
  const status = useWritingStatus();
  const contacts = useContacts();
  const opportunities = useMyOpportunities(["saved", "interested"], "");
  const resumes = useResumes();
  const drafts = useDrafts(["draft", "pending_review", "approved", "rejected", "failed"]);
  const { generate } = useDraftMutations();
  const [form, setForm] = useState({
    contact_id: params.get("contact") ?? "",
    opportunity_id: "",
    resume_id: "",
    purpose: "internship_inquiry",
    tone: "professional",
    extra_context: "",
  });
  const set = (name: keyof typeof form) => (value: string) =>
    setForm((f) => ({ ...f, [name]: value }));
  const sendable = (contacts.data ?? []).filter((c) => !c.do_not_contact);

  const run = () => {
    const body: Record<string, unknown> = {
      contact_id: form.contact_id,
      purpose: form.purpose,
      tone: form.tone,
    };
    if (form.opportunity_id) body.opportunity_id = form.opportunity_id;
    if (form.resume_id) body.resume_id = form.resume_id;
    if (form.extra_context.trim()) body.extra_context = form.extra_context.trim();
    generate.mutate(body, { onSuccess: (draft) => setOpen(draft.id) });
  };

  return (
    <div className="grid gap-5">
      <PageHeader
        title="Email Generator"
        description="Personalised first emails written only from your verified facts. Nothing is sent from here: every email goes to the Review Queue first."
      />
      <PreviewNotice />
      {status.data && !status.data.ai_configured ? (
        <p className="text-sm text-muted-foreground">
          AI writing needs a Gemini API key on the server (GEMINI_API_KEY). You can still edit
          drafts you already have.
        </p>
      ) : null}
      {open ? (
        <>
          <Button variant="ghost" className="w-fit" onClick={() => setOpen(null)}>
            ← All drafts
          </Button>
          <DraftEditor id={open} onGone={() => setOpen(null)} />
        </>
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Write a new email</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <SelectField
                  label="To"
                  value={form.contact_id}
                  options={sendable.map((c) => ({
                    value: c.id,
                    label: `${c.full_name}${c.company_name ? ` (${c.company_name})` : ""}`,
                  }))}
                  placeholder="Choose a contact"
                  onChange={set("contact_id")}
                />
                <SelectField
                  label="About"
                  value={form.opportunity_id}
                  options={(opportunities.data ?? []).map((o) => ({
                    value: o.id,
                    label: `${o.title} at ${o.company_name}`,
                  }))}
                  placeholder="No specific opportunity"
                  onChange={set("opportunity_id")}
                />
                <SelectField
                  label="Goal"
                  value={form.purpose}
                  options={PURPOSES}
                  onChange={(v) => set("purpose")(v || "internship_inquiry")}
                />
                <SelectField
                  label="Tone"
                  value={form.tone}
                  options={TONES}
                  onChange={(v) => set("tone")(v || "professional")}
                />
                <SelectField
                  label="Resume"
                  value={form.resume_id}
                  options={(resumes.data ?? []).map((r) => ({ value: r.id, label: r.name }))}
                  placeholder="The recommended one"
                  onChange={set("resume_id")}
                />
              </div>
              <TextAreaField
                label="Anything else to mention (optional)"
                value={form.extra_context}
                onChange={set("extra_context")}
                rows={2}
                placeholder="In your own words, e.g. we met at the Pune career fair"
              />
              <p className="text-xs text-muted-foreground">
                The AI only sees your profile, your{" "}
                <Link href="/profile" className="underline">
                  verified facts
                </Link>
                , the role and any saved company research. Unverified facts are never used.
              </p>
              <div className="flex items-center gap-2">
                <Button
                  disabled={
                    !signedIn ||
                    !status.data?.ai_configured ||
                    !form.contact_id ||
                    generate.isPending
                  }
                  onClick={run}
                >
                  <SparklesIcon /> {generate.isPending ? "Writing…" : "Generate email"}
                </Button>
                {generate.error ? (
                  <span role="alert" className="text-sm text-destructive">
                    {errorMessage(generate.error)}
                  </span>
                ) : null}
              </div>
            </CardContent>
          </Card>
          <section className="grid gap-2">
            <h2 className="font-medium">Your drafts</h2>
            {signedIn && drafts.isPending ? <LoadingRows /> : null}
            {drafts.isError ? <ErrorState error={drafts.error} /> : null}
            {(drafts.data ?? []).length === 0 && !drafts.isPending ? (
              <EmptyState icon={MailPlusIcon} title="No drafts yet">
                Generate one above. Drafts stay here until you send them to review.
              </EmptyState>
            ) : null}
            <ul className="grid gap-2">
              {(drafts.data ?? []).map((d) => (
                <li key={d.id}>
                  <Card>
                    <CardContent className="pt-4">
                      <button
                        type="button"
                        className="grid w-full gap-1 text-left"
                        onClick={() => setOpen(d.id)}
                      >
                        <span className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-medium hover:underline">{d.subject}</span>
                          <Badge variant={d.status === "approved" ? "default" : "outline"}>
                            {DRAFT_STATUS_LABELS[d.status] ?? d.status}
                          </Badge>
                        </span>
                        <span className="text-sm text-muted-foreground">
                          To {d.contact_name}
                          {d.company_name ? ` at ${d.company_name}` : ""} · v{d.version}
                        </span>
                      </button>
                    </CardContent>
                  </Card>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  );
}

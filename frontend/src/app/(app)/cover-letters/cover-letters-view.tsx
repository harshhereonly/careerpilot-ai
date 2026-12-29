"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { DownloadIcon, FileTextIcon, PlusIcon, SparklesIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";

import { ConfirmButton } from "@/components/common/confirm";
import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
  PreviewNotice,
  SaveStatus,
} from "@/components/common/states";
import { SelectField, TextAreaField, TextField } from "@/components/forms/fields";
import { QualityPanel } from "@/components/writing/quality-panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { errorMessage } from "@/lib/api/client";
import { useMyOpportunities } from "@/lib/api/opportunities";
import { useResumes } from "@/lib/api/resumes";
import {
  TONES,
  useLetter,
  useLetterMutations,
  useLetters,
  useWritingStatus,
  type LetterDetail,
} from "@/lib/api/writing";

export function CoverLettersView() {
  const signedIn = useSignedIn();
  const letters = useLetters();
  const [open, setOpen] = useState<string | null>(null);
  const [mode, setMode] = useState<"generate" | "write" | null>(null);
  return (
    <div className="grid gap-5">
      <PageHeader
        title="Cover Letters"
        description="Letters grounded in your verified facts, with every saved version kept and private PDF export."
        actions={
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={!signedIn}
              onClick={() => setMode(mode === "write" ? null : "write")}
            >
              <PlusIcon /> Write my own
            </Button>
            <Button
              size="sm"
              disabled={!signedIn}
              onClick={() => setMode(mode === "generate" ? null : "generate")}
            >
              <SparklesIcon /> Generate
            </Button>
          </div>
        }
      />
      <PreviewNotice />
      {mode === "generate" ? (
        <GenerateForm
          onDone={(id) => {
            setMode(null);
            setOpen(id);
          }}
        />
      ) : null}
      {mode === "write" ? (
        <WriteForm
          onDone={(id) => {
            setMode(null);
            if (id) setOpen(id);
          }}
        />
      ) : null}
      {open ? (
        <>
          <Button variant="ghost" className="w-fit" onClick={() => setOpen(null)}>
            ← All letters
          </Button>
          <LetterEditor id={open} onGone={() => setOpen(null)} />
        </>
      ) : (
        <>
          {signedIn && letters.isPending ? <LoadingRows /> : null}
          {letters.isError ? <ErrorState error={letters.error} /> : null}
          {(letters.data ?? []).length === 0 && !letters.isPending ? (
            <EmptyState icon={FileTextIcon} title="No cover letters yet">
              Generate one for a saved opportunity, or write your own.
            </EmptyState>
          ) : null}
          <ul className="grid gap-2 sm:grid-cols-2">
            {(letters.data ?? []).map((l) => (
              <li key={l.id}>
                <Card className="h-full">
                  <CardContent className="pt-4">
                    <button
                      type="button"
                      className="grid w-full gap-1 text-left"
                      onClick={() => setOpen(l.id)}
                    >
                      <span className="font-medium hover:underline">{l.title}</span>
                      <span className="text-sm text-muted-foreground">
                        {[l.role_title, l.company_name].filter(Boolean).join(" at ") ||
                          "No role set"}
                      </span>
                      <span className="flex gap-1">
                        <Badge variant={l.status === "final" ? "default" : "outline"}>
                          {l.status === "final" ? "Final" : "Draft"}
                        </Badge>
                        <Badge variant="outline">v{l.version}</Badge>
                        {l.has_pdf ? <Badge variant="secondary">PDF</Badge> : null}
                      </span>
                    </button>
                  </CardContent>
                </Card>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function GenerateForm({ onDone }: { onDone: (id: string) => void }) {
  const status = useWritingStatus();
  const opportunities = useMyOpportunities(["saved", "interested"], "");
  const resumes = useResumes();
  const { generate } = useLetterMutations();
  const [form, setForm] = useState({
    opportunity_id: "",
    company_name: "",
    role_title: "",
    job_description: "",
    resume_id: "",
    tone: "professional",
    extra_context: "",
  });
  const set = (name: keyof typeof form) => (value: string) =>
    setForm((f) => ({ ...f, [name]: value }));
  const ready = form.opportunity_id || (form.company_name.trim() && form.role_title.trim());
  const run = () => {
    const body: Record<string, unknown> = { tone: form.tone };
    for (const key of [
      "opportunity_id",
      "company_name",
      "role_title",
      "job_description",
      "resume_id",
      "extra_context",
    ] as const) {
      if (form[key].trim()) body[key] = form[key].trim();
    }
    generate.mutate(body, { onSuccess: (letter) => onDone(letter.id) });
  };
  return (
    <Card>
      <CardHeader>
        <CardTitle>Generate a cover letter</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4">
        {status.data && !status.data.ai_configured ? (
          <p className="text-sm text-muted-foreground">
            AI writing needs GEMINI_API_KEY on the server.
          </p>
        ) : null}
        <SelectField
          label="Opportunity"
          value={form.opportunity_id}
          options={(opportunities.data ?? []).map((o) => ({
            value: o.id,
            label: `${o.title} at ${o.company_name}`,
          }))}
          placeholder="Or type the role below"
          onChange={set("opportunity_id")}
        />
        {!form.opportunity_id ? (
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label="Company" value={form.company_name} onChange={set("company_name")} />
            <TextField label="Role" value={form.role_title} onChange={set("role_title")} />
          </div>
        ) : null}
        {!form.opportunity_id ? (
          <TextAreaField
            label="Job description (paste)"
            value={form.job_description}
            onChange={set("job_description")}
            rows={4}
          />
        ) : null}
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField
            label="Resume"
            value={form.resume_id}
            options={(resumes.data ?? []).map((r) => ({ value: r.id, label: r.name }))}
            placeholder="The recommended one"
            onChange={set("resume_id")}
          />
          <SelectField
            label="Tone"
            value={form.tone}
            options={TONES}
            onChange={(v) => set("tone")(v || "professional")}
          />
        </div>
        <TextAreaField
          label="Anything else to mention (optional)"
          value={form.extra_context}
          onChange={set("extra_context")}
          rows={2}
        />
        <div className="flex items-center gap-2">
          <Button
            disabled={!ready || !status.data?.ai_configured || generate.isPending}
            onClick={run}
          >
            <SparklesIcon /> {generate.isPending ? "Writing…" : "Generate"}
          </Button>
          {generate.error ? (
            <span role="alert" className="text-sm text-destructive">
              {errorMessage(generate.error)}
            </span>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}

function WriteForm({ onDone }: { onDone: (id?: string) => void }) {
  const { create } = useLetterMutations();
  const [form, setForm] = useState({ title: "", company_name: "", role_title: "", body: "" });
  const set = (name: keyof typeof form) => (value: string) =>
    setForm((f) => ({ ...f, [name]: value }));
  return (
    <Card>
      <CardHeader>
        <CardTitle>Write a cover letter</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField label="Title" value={form.title} onChange={set("title")} />
          <TextField label="Company" value={form.company_name} onChange={set("company_name")} />
          <TextField label="Role" value={form.role_title} onChange={set("role_title")} />
        </div>
        <TextAreaField label="Letter" value={form.body} onChange={set("body")} rows={10} />
        <div className="flex gap-2">
          <Button
            disabled={!form.title.trim() || !form.body.trim() || create.isPending}
            onClick={() =>
              create.mutate(
                {
                  title: form.title.trim(),
                  body: form.body,
                  company_name: form.company_name.trim() || null,
                  role_title: form.role_title.trim() || null,
                },
                { onSuccess: (l) => onDone(l.id) },
              )
            }
          >
            Save
          </Button>
          <Button variant="ghost" onClick={() => onDone()}>
            Cancel
          </Button>
          {create.error ? (
            <span role="alert" className="text-sm text-destructive">
              {errorMessage(create.error)}
            </span>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}

function LetterEditor({ id, onGone }: { id: string; onGone: () => void }) {
  const letter = useLetter(id);
  if (letter.isPending) return <LoadingRows rows={6} />;
  if (letter.isError) return <ErrorState error={letter.error} />;
  return (
    <Editor key={`${letter.data.id}-${letter.data.version}`} letter={letter.data} onGone={onGone} />
  );
}

function Editor({ letter, onGone }: { letter: LetterDetail; onGone: () => void }) {
  const m = useLetterMutations();
  const [title, setTitle] = useState(letter.title);
  const [body, setBody] = useState(letter.body);
  const download = (version?: number) =>
    m.download.mutate(
      { id: letter.id, version },
      { onSuccess: ({ url }) => window.open(url, "_blank", "noopener,noreferrer") },
    );
  const error = m.exportPdf.error ?? m.download.error ?? m.restore.error ?? m.remove.error;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          {letter.title} <Badge variant="outline">v{letter.version}</Badge>
          {letter.ai_model ? (
            <Badge variant="outline">{letter.ai_model}</Badge>
          ) : (
            <Badge variant="outline">Written by you</Badge>
          )}
        </CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <div className="grid gap-4">
          <TextField label="Title" value={title} onChange={setTitle} />
          <TextAreaField label="Letter" value={body} onChange={setBody} rows={18} />
          <div className="flex flex-wrap items-center gap-2">
            <Button
              disabled={m.update.isPending || (body === letter.body && title === letter.title)}
              onClick={() =>
                m.update.mutate({
                  id: letter.id,
                  title: title.trim(),
                  ...(body !== letter.body ? { body } : {}),
                })
              }
            >
              Save as v{body !== letter.body ? letter.version + 1 : letter.version}
            </Button>
            <SaveStatus
              pending={m.update.isPending}
              error={m.update.error}
              saved={m.update.isSuccess}
            />
            <Button
              variant="outline"
              onClick={() =>
                m.update.mutate({
                  id: letter.id,
                  status: letter.status === "final" ? "draft" : "final",
                })
              }
            >
              {letter.status === "final" ? "Mark as draft" : "Mark as final"}
            </Button>
            {letter.has_pdf ? (
              <Button variant="outline" disabled={m.download.isPending} onClick={() => download()}>
                <DownloadIcon /> Download PDF
              </Button>
            ) : (
              <Button
                variant="outline"
                disabled={m.exportPdf.isPending || body !== letter.body}
                onClick={() => m.exportPdf.mutate(letter.id)}
              >
                <FileTextIcon /> {m.exportPdf.isPending ? "Exporting…" : "Export PDF"}
              </Button>
            )}
            <ConfirmButton
              trigger={
                <Button variant="ghost" className="text-destructive">
                  <Trash2Icon /> Delete
                </Button>
              }
              title="Delete this cover letter?"
              description="All versions and their PDFs are deleted."
              confirmLabel="Delete"
              onConfirm={() => m.remove.mutateAsync(letter.id).then(onGone)}
            />
          </div>
          {error ? (
            <p role="alert" className="text-sm text-destructive">
              {errorMessage(error)}
            </p>
          ) : null}
        </div>
        <div className="grid content-start gap-3">
          <QualityPanel
            quality={letter.quality}
            facts={letter.facts_used}
            explanation={letter.explanation}
          />
          <section className="grid gap-2 rounded-lg border p-3 text-sm">
            <h3 className="font-medium">Versions</h3>
            <ol className="grid gap-2">
              {letter.versions.map((v) => (
                <li key={v.version} className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    v{v.version} · {v.note ?? "saved"}
                    <span className="block text-xs text-muted-foreground">
                      {new Date(v.created_at).toLocaleString()}
                    </span>
                  </span>
                  <span className="flex gap-1">
                    {v.has_pdf ? (
                      <Button size="sm" variant="ghost" onClick={() => download(v.version)}>
                        PDF
                      </Button>
                    ) : null}
                    {v.version !== letter.version ? (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => m.restore.mutate({ id: letter.id, version: v.version })}
                      >
                        Restore
                      </Button>
                    ) : (
                      <Badge variant="outline">Current</Badge>
                    )}
                  </span>
                </li>
              ))}
            </ol>
          </section>
        </div>
      </CardContent>
    </Card>
  );
}

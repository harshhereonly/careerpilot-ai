"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { ClipboardListIcon, ExternalLinkIcon, Trash2Icon } from "lucide-react";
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
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import {
  APPLICATION_STATUSES,
  OUTREACH_STATUSES,
  statusLabel,
  useApplication,
  useApplicationMutations,
  useApplications,
  type ApplicationDetail,
} from "@/lib/api/applications";
import { errorMessage } from "@/lib/api/client";
import { useResumes } from "@/lib/api/resumes";

const ACTIVE = [
  "interested",
  "researching",
  "ready_to_apply",
  "applied",
  "recruiter_contacted",
  "assessment",
  "interview_scheduled",
];
const STATUS_OPTIONS = APPLICATION_STATUSES.map((s) => ({ value: s.value, label: s.label }));
const OUTREACH_OPTIONS = OUTREACH_STATUSES.map((s) => ({ value: s.value, label: s.label }));

export function ApplicationsView() {
  const signedIn = useSignedIn();
  const apps = useApplications();
  const [filter, setFilter] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const { update } = useApplicationMutations();
  const list = (apps.data ?? []).filter((a) =>
    filter === "active" ? ACTIVE.includes(a.status) : !filter || a.status === filter,
  );
  const counts = new Map<string, number>();
  for (const a of apps.data ?? []) counts.set(a.status, (counts.get(a.status) ?? 0) + 1);

  return (
    <div className="grid gap-5">
      <PageHeader
        title="Applications"
        description="Every application, its status and its history. Outreach status is tracked separately."
      />
      <PreviewNotice />
      <div className="flex flex-wrap gap-1.5">
        <Button
          size="sm"
          variant={filter === "" ? "default" : "outline"}
          onClick={() => setFilter("")}
        >
          All ({apps.data?.length ?? 0})
        </Button>
        <Button
          size="sm"
          variant={filter === "active" ? "default" : "outline"}
          onClick={() => setFilter("active")}
        >
          In progress
        </Button>
        {APPLICATION_STATUSES.map((s) => (
          <Button
            key={s.value}
            size="sm"
            variant={filter === s.value ? "default" : "outline"}
            onClick={() => setFilter(s.value)}
          >
            {s.label} ({counts.get(s.value) ?? 0})
          </Button>
        ))}
      </div>
      {update.error ? (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(update.error)}
        </p>
      ) : null}
      {signedIn && apps.isPending ? <LoadingRows /> : null}
      {apps.isError ? <ErrorState error={apps.error} /> : null}
      {list.length === 0 && !apps.isPending ? (
        <EmptyState icon={ClipboardListIcon} title="No applications here">
          Use &quot;Track application&quot; on a listing or a saved opportunity to start one.
        </EmptyState>
      ) : null}
      <ul className="grid gap-3">
        {list.map((a) => (
          <li key={a.id}>
            <Card>
              <CardContent className="grid gap-3 pt-4 sm:grid-cols-[1fr_14rem] sm:items-start">
                <button
                  type="button"
                  className="grid gap-1 text-left"
                  onClick={() => setOpen(a.id)}
                >
                  <span className="font-medium hover:underline">{a.title}</span>
                  <span className="text-sm text-muted-foreground">
                    {a.company_name}
                    {a.location ? ` · ${a.location}` : ""}
                  </span>
                  <span className="flex flex-wrap gap-1.5">
                    <Badge variant="secondary">
                      Outreach:{" "}
                      {OUTREACH_STATUSES.find((o) => o.value === a.outreach_status)?.label}
                    </Badge>
                    {a.resume_name ? (
                      <Badge variant="outline">Resume: {a.resume_name}</Badge>
                    ) : null}
                    {a.next_step ? <Badge variant="outline">Next: {a.next_step}</Badge> : null}
                    {a.applied_at ? (
                      <Badge variant="outline">
                        Applied {new Date(a.applied_at).toLocaleDateString()}
                      </Badge>
                    ) : null}
                  </span>
                </button>
                <SelectField
                  label="Status"
                  value={a.status}
                  options={STATUS_OPTIONS}
                  placeholder="Status"
                  onChange={(v) => v && update.mutate({ id: a.id, status: v })}
                />
              </CardContent>
            </Card>
          </li>
        ))}
      </ul>
      <Sheet open={Boolean(open)} onOpenChange={(o) => !o && setOpen(null)}>
        <SheetContent className="w-full overflow-y-auto data-[side=right]:sm:max-w-xl">
          {open ? <Detail id={open} onDeleted={() => setOpen(null)} /> : null}
        </SheetContent>
      </Sheet>
    </div>
  );
}

function Detail({ id, onDeleted }: { id: string; onDeleted: () => void }) {
  const app = useApplication(id);
  if (app.isPending) return <LoadingRows />;
  if (app.isError) return <ErrorState error={app.error} />;
  return <DetailForm key={app.data.updated_at} app={app.data} onDeleted={onDeleted} />;
}

function DetailForm({ app, onDeleted }: { app: ApplicationDetail; onDeleted: () => void }) {
  const { update, remove } = useApplicationMutations();
  const resumes = useResumes();
  const [notes, setNotes] = useState(app.notes ?? "");
  const [nextStep, setNextStep] = useState(app.next_step ?? "");
  const [nextAt, setNextAt] = useState(app.next_step_at?.slice(0, 10) ?? "");
  const [statusNote, setStatusNote] = useState("");
  const resumeOptions = (resumes.data ?? []).map((r) => ({ value: r.id, label: r.name }));

  return (
    <div className="grid gap-5 p-4">
      <SheetHeader className="p-0">
        <SheetTitle>{app.title}</SheetTitle>
        <SheetDescription>{app.company_name}</SheetDescription>
      </SheetHeader>
      {app.url ? (
        <a
          href={app.url}
          target="_blank"
          rel="noopener noreferrer"
          className={buttonVariants({ variant: "outline", size: "sm" }) + " w-fit"}
        >
          <ExternalLinkIcon /> Open the listing
        </a>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <SelectField
          label="Application status"
          value={app.status}
          options={STATUS_OPTIONS}
          onChange={(v) =>
            v && update.mutate({ id: app.id, status: v, status_note: statusNote || undefined })
          }
        />
        <SelectField
          label="Outreach status"
          value={app.outreach_status}
          options={OUTREACH_OPTIONS}
          onChange={(v) => v && update.mutate({ id: app.id, outreach_status: v })}
        />
        <SelectField
          label="Resume used"
          value={app.resume_id ?? ""}
          options={resumeOptions}
          placeholder="None"
          onChange={(v) =>
            update.mutate(v ? { id: app.id, resume_id: v } : { id: app.id, clear_resume: true })
          }
        />
        <TextField
          label="Note for the next status change"
          value={statusNote}
          onChange={setStatusNote}
          placeholder="Optional"
        />
      </div>
      <div className="grid gap-3 sm:grid-cols-[1fr_10rem]">
        <TextField
          label="Next step"
          value={nextStep}
          onChange={setNextStep}
          placeholder="Prepare for the technical round"
        />
        <TextField label="By" type="date" value={nextAt} onChange={setNextAt} />
      </div>
      <TextAreaField label="Notes" value={notes} onChange={setNotes} rows={4} />
      <div className="flex flex-wrap items-center gap-2">
        <Button
          disabled={update.isPending}
          onClick={() =>
            update.mutate({
              id: app.id,
              notes,
              next_step: nextStep,
              next_step_at: nextAt ? new Date(nextAt).toISOString() : undefined,
            })
          }
        >
          Save
        </Button>
        <SaveStatus pending={update.isPending} error={update.error} saved={update.isSuccess} />
        <ConfirmButton
          trigger={
            <Button variant="ghost" className="ml-auto text-destructive">
              <Trash2Icon /> Delete
            </Button>
          }
          title="Delete this application?"
          description="Its status history is deleted too. The opportunity stays in your saved list."
          confirmLabel="Delete"
          onConfirm={() => remove.mutateAsync(app.id).then(onDeleted)}
        />
      </div>
      <section className="grid gap-2">
        <h3 className="font-medium">History</h3>
        <ol className="grid gap-2 border-l pl-4">
          {app.history.map((h, i) => (
            <li key={i} className="text-sm">
              <span className="font-medium">{statusLabel(h.to_status)}</span>
              {h.from_status ? (
                <span className="text-muted-foreground"> from {statusLabel(h.from_status)}</span>
              ) : null}
              <span className="block text-xs text-muted-foreground">
                {new Date(h.created_at).toLocaleString()}
                {h.note ? ` · ${h.note}` : ""}
              </span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

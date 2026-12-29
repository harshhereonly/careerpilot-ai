"use client";

import { SendIcon, Trash2Icon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { ConfirmButton } from "@/components/common/confirm";
import { ErrorState, LoadingRows } from "@/components/common/states";
import { TextAreaField, TextField } from "@/components/forms/fields";
import { QualityPanel } from "@/components/writing/quality-panel";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { errorMessage } from "@/lib/api/client";
import {
  DRAFT_STATUS_LABELS,
  useDraft,
  useDraftMutations,
  type DraftDetail,
} from "@/lib/api/writing";

export function DraftEditor({ id, onGone }: { id: string; onGone: () => void }) {
  const draft = useDraft(id);
  if (draft.isPending) return <LoadingRows rows={6} />;
  if (draft.isError) return <ErrorState error={draft.error} />;
  return (
    <Editor key={`${draft.data.id}-${draft.data.version}`} draft={draft.data} onGone={onGone} />
  );
}

function Editor({ draft, onGone }: { draft: DraftDetail; onGone: () => void }) {
  const m = useDraftMutations();
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const locked = draft.status === "sending" || draft.status === "sent";
  const dirty = subject !== draft.subject || body !== draft.body;
  const error =
    m.edit.error ?? m.variant.error ?? m.submit.error ?? m.cancel.error ?? m.remove.error;

  return (
    <Card>
      <CardHeader className="gap-1">
        <CardTitle className="flex flex-wrap items-center gap-2">
          Email to {draft.contact_name}
          <Badge variant="outline">{DRAFT_STATUS_LABELS[draft.status] ?? draft.status}</Badge>
          <Badge variant="outline">v{draft.version}</Badge>
        </CardTitle>
        <p className="text-sm text-muted-foreground">
          {draft.contact_email ?? "No email address"}
          {draft.company_name ? ` · ${draft.company_name}` : ""}
          {draft.opportunity_title ? ` · about ${draft.opportunity_title}` : ""}
          {draft.ai_model ? ` · written by ${draft.ai_model}` : ""}
        </p>
      </CardHeader>
      <CardContent className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <div className="grid gap-4">
          {draft.send_blockers.length ? (
            <p className="rounded-lg border border-destructive/40 p-3 text-sm text-destructive">
              This cannot be sent yet: {draft.send_blockers.join(" ")}
            </p>
          ) : null}
          {draft.status === "approved" ? (
            <p className="text-sm text-muted-foreground">
              Approved. Editing it will withdraw the approval and send it back to review.
            </p>
          ) : null}
          <TextField label="Subject" value={subject} onChange={setSubject} />
          {draft.subject_options.length > 1 ? (
            <div className="flex flex-wrap gap-1.5">
              {draft.subject_options.map((option, index) => (
                <Button
                  key={option}
                  size="sm"
                  variant={option === draft.subject ? "secondary" : "outline"}
                  disabled={locked || m.variant.isPending}
                  onClick={() => m.variant.mutate({ id: draft.id, subject_index: index })}
                >
                  {option}
                </Button>
              ))}
            </div>
          ) : null}
          <TextAreaField label="Email" value={body} onChange={setBody} rows={14} />
          <div className="flex flex-wrap gap-1.5">
            <Button
              size="sm"
              variant="outline"
              disabled={locked || m.variant.isPending}
              onClick={() => m.variant.mutate({ id: draft.id, body: "main" })}
            >
              Original
            </Button>
            {draft.short_version ? (
              <Button
                size="sm"
                variant="outline"
                disabled={locked || m.variant.isPending}
                onClick={() => m.variant.mutate({ id: draft.id, body: "short" })}
              >
                Use short version
              </Button>
            ) : null}
            {draft.formal_version ? (
              <Button
                size="sm"
                variant="outline"
                disabled={locked || m.variant.isPending}
                onClick={() => m.variant.mutate({ id: draft.id, body: "formal" })}
              >
                Use formal version
              </Button>
            ) : null}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              disabled={locked || !dirty || m.edit.isPending}
              onClick={() => m.edit.mutate({ id: draft.id, subject: subject.trim(), body })}
            >
              Save edits
            </Button>
            {["draft", "rejected", "failed"].includes(draft.status) ? (
              <Button
                disabled={dirty || m.submit.isPending}
                onClick={() => m.submit.mutate({ id: draft.id })}
              >
                <SendIcon /> Send to review
              </Button>
            ) : null}
            {draft.status === "pending_review" || draft.status === "approved" ? (
              <Link href="/review" className={buttonVariants()}>
                Open Review Queue
              </Link>
            ) : null}
            {!locked && draft.status !== "cancelled" ? (
              <Button
                variant="ghost"
                disabled={m.cancel.isPending}
                onClick={() => m.cancel.mutate({ id: draft.id })}
              >
                Cancel email
              </Button>
            ) : null}
            {["draft", "pending_review", "rejected", "cancelled"].includes(draft.status) ? (
              <ConfirmButton
                trigger={
                  <Button variant="ghost" className="text-destructive">
                    <Trash2Icon /> Delete
                  </Button>
                }
                title="Delete this draft?"
                description="Its review history is deleted with it."
                confirmLabel="Delete"
                onConfirm={() => m.remove.mutateAsync(draft.id).then(onGone)}
              />
            ) : null}
          </div>
          {dirty ? (
            <p className="text-xs text-muted-foreground">
              Save your edits before sending to review.
            </p>
          ) : null}
          {error ? (
            <p role="alert" className="text-sm text-destructive">
              {errorMessage(error)}
            </p>
          ) : null}
          {draft.rejected_reason ? (
            <p className="text-sm text-muted-foreground">Rejected: {draft.rejected_reason}</p>
          ) : null}
        </div>
        <div className="grid content-start gap-3">
          <QualityPanel
            quality={draft.quality}
            facts={draft.facts_used}
            explanation={draft.explanation}
          />
          <History draft={draft} />
        </div>
      </CardContent>
    </Card>
  );
}

export function History({ draft }: { draft: DraftDetail }) {
  if (!draft.reviews.length) return null;
  return (
    <section className="grid gap-1 rounded-lg border p-3 text-sm">
      <h3 className="font-medium">Review history</h3>
      <ol className="grid gap-1">
        {draft.reviews.map((r) => (
          <li key={`${r.created_at}-${r.action}`} className="text-muted-foreground">
            <span className="font-medium text-foreground capitalize">{r.action}</span> v{r.version}{" "}
            · {new Date(r.created_at).toLocaleString()}
            {r.note ? ` · ${r.note}` : ""}
          </li>
        ))}
      </ol>
    </section>
  );
}

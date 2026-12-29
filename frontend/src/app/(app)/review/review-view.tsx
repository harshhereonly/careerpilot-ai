"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { CheckIcon, InboxIcon, XIcon } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
  PreviewNotice,
} from "@/components/common/states";
import { ConfirmButton } from "@/components/common/confirm";
import { EmailStatusBadge } from "@/components/contacts/email-status";
import { TextField } from "@/components/forms/fields";
import { History } from "@/components/writing/draft-editor";
import { QualityPanel } from "@/components/writing/quality-panel";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { errorMessage } from "@/lib/api/client";
import {
  DRAFT_STATUS_LABELS,
  useDraft,
  useDraftMutations,
  useReviewQueue,
  type DraftDetail,
} from "@/lib/api/writing";
import { useGmailMutations, useGmailStatus } from "@/lib/api/gmail";

export function ReviewView() {
  const signedIn = useSignedIn();
  const queue = useReviewQueue();
  const params = useSearchParams();
  const [open, setOpen] = useState<string | null>(params.get("draft"));
  const items = queue.data ?? [];
  return (
    <div className="grid gap-5">
      <PageHeader
        title="Review Queue"
        description="Read every email before it can be sent. Approval covers the exact text you read; any later edit needs a new approval."
      />
      <PreviewNotice />
      {signedIn && queue.isPending ? <LoadingRows /> : null}
      {queue.isError ? <ErrorState error={queue.error} /> : null}
      {items.length === 0 && !queue.isPending ? (
        <EmptyState icon={InboxIcon} title="Nothing to review">
          Emails you send to review from the{" "}
          <Link href="/email-generator" className="underline">
            Email Generator
          </Link>{" "}
          appear here.
        </EmptyState>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-[20rem_1fr]">
        <ul className="grid content-start gap-2">
          {items.map((d) => (
            <li key={d.id}>
              <button
                type="button"
                onClick={() => setOpen(d.id)}
                className={`grid w-full gap-1 rounded-lg border p-3 text-left text-sm ${open === d.id ? "border-primary" : ""}`}
              >
                <span className="font-medium">{d.subject}</span>
                <span className="text-muted-foreground">To {d.contact_name}</span>
                <span className="flex gap-1">
                  <Badge variant={d.status === "approved" ? "default" : "outline"}>
                    {DRAFT_STATUS_LABELS[d.status]}
                  </Badge>
                  {d.send_blockers.length ? <Badge variant="destructive">Blocked</Badge> : null}
                </span>
              </button>
            </li>
          ))}
        </ul>
        {open ? (
          <ReviewPanel id={open} onDone={() => setOpen(null)} />
        ) : items.length ? (
          <p className="text-sm text-muted-foreground">Choose an email to review.</p>
        ) : null}
      </div>
    </div>
  );
}

function ReviewPanel({ id, onDone }: { id: string; onDone: () => void }) {
  const draft = useDraft(id);
  if (draft.isPending) return <LoadingRows rows={6} />;
  if (draft.isError) return <ErrorState error={draft.error} />;
  return (
    <Decision
      key={`${draft.data.id}-${draft.data.version}-${draft.data.status}`}
      draft={draft.data}
      onDone={onDone}
    />
  );
}

function Decision({ draft, onDone }: { draft: DraftDetail; onDone: () => void }) {
  const m = useDraftMutations();
  const [read, setRead] = useState(false);
  const [reason, setReason] = useState("");
  const errors = draft.quality.issues.filter((i) => i.severity === "error");
  const canApprove =
    draft.status === "pending_review" && draft.send_blockers.length === 0 && errors.length === 0;
  const error = m.approve.error ?? m.reject.error ?? m.withdraw.error;

  return (
    <Card>
      <CardHeader className="gap-1">
        <CardTitle>{draft.subject}</CardTitle>
        <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          To {draft.contact_name} &lt;{draft.contact_email ?? "no address"}&gt;{" "}
          <EmailStatusBadge status={draft.contact_email_status} /> · version {draft.version}
        </div>
      </CardHeader>
      <CardContent className="grid gap-4 lg:grid-cols-[1fr_18rem]">
        <div className="grid gap-4">
          <pre className="rounded-lg border bg-muted/30 p-4 font-sans text-sm whitespace-pre-wrap">
            {draft.body}
          </pre>
          {draft.send_blockers.length ? (
            <p className="text-sm text-destructive">
              Cannot be approved: {draft.send_blockers.join(" ")}
            </p>
          ) : null}
          {errors.length ? (
            <p className="text-sm text-destructive">
              Fix the quality errors first, in the Email Generator.
            </p>
          ) : null}
          {draft.status === "pending_review" ? (
            <>
              <label className="flex items-start gap-2 text-sm">
                <Checkbox
                  checked={read}
                  onCheckedChange={(v) => setRead(Boolean(v))}
                  disabled={!canApprove}
                />
                <span>
                  I have read this email and I want it sent to{" "}
                  {draft.contact_email ?? "this contact"} exactly as written.
                </span>
              </label>
              <div className="flex flex-wrap gap-2">
                <Button
                  disabled={!canApprove || !read || m.approve.isPending}
                  onClick={() =>
                    m.approve.mutate({ id: draft.id, version: draft.version, confirm: true })
                  }
                >
                  <CheckIcon /> Approve
                </Button>
                <Link
                  href={`/email-generator?draft=${draft.id}`}
                  className={buttonVariants({ variant: "outline" })}
                >
                  Edit
                </Link>
              </div>
              <div className="grid gap-2 sm:grid-cols-[1fr_auto] sm:items-end">
                <TextField
                  label="Reason (optional)"
                  value={reason}
                  onChange={setReason}
                  placeholder="Too long, wrong person…"
                />
                <Button
                  variant="outline"
                  disabled={m.reject.isPending}
                  onClick={() =>
                    m.reject.mutate(
                      { id: draft.id, reason: reason.trim() || undefined },
                      { onSuccess: onDone },
                    )
                  }
                >
                  <XIcon /> Reject
                </Button>
              </div>
            </>
          ) : null}
          {draft.status === "approved" ? (
            <SendBox draft={draft} onWithdraw={() => m.withdraw.mutate({ id: draft.id })} />
          ) : null}
          {draft.status === "failed" ? (
            <p className="text-sm text-destructive">
              Sending failed. Submit it for review again to retry.
            </p>
          ) : null}
          {error ? (
            <p role="alert" className="text-sm text-destructive">
              {errorMessage(error)}
            </p>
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

function SendBox({ draft, onWithdraw }: { draft: DraftDetail; onWithdraw: () => void }) {
  const gmail = useGmailStatus();
  const { send } = useGmailMutations();
  const connected = gmail.data?.status === "connected";
  const full = gmail.data ? gmail.data.sent_today >= gmail.data.daily_limit : false;
  return (
    <div className="grid gap-2 text-sm">
      <p>
        Approved {draft.approved_at ? new Date(draft.approved_at).toLocaleString() : ""}. Nothing is
        sent until you press Send.
      </p>
      {!connected ? (
        <p className="text-muted-foreground">
          <Link href="/gmail" className="underline">
            Connect Gmail
          </Link>{" "}
          to send it.
        </p>
      ) : null}
      {gmail.data?.sending_paused ? (
        <p className="text-muted-foreground">Sending is paused in your Gmail settings.</p>
      ) : null}
      {connected && full ? (
        <p className="text-muted-foreground">You reached today&apos;s sending limit.</p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <ConfirmButton
          trigger={
            <Button disabled={!connected || full || gmail.data?.sending_paused || send.isPending}>
              {send.isPending ? "Sending…" : `Send to ${draft.contact_email ?? draft.contact_name}`}
            </Button>
          }
          title="Send this email now?"
          description={`It is sent from ${gmail.data?.email ?? "your Gmail"} exactly as approved: "${draft.subject}".`}
          confirmLabel="Send"
          onConfirm={() => send.mutateAsync({ id: draft.id, version: draft.version })}
        />
        <Button variant="outline" onClick={onWithdraw}>
          Withdraw approval
        </Button>
      </div>
      {send.error ? (
        <p role="alert" className="text-destructive">
          {errorMessage(send.error)}
        </p>
      ) : null}
      {send.isSuccess ? <p role="status">Sent. Follow-ups will wait for your review.</p> : null}
    </div>
  );
}

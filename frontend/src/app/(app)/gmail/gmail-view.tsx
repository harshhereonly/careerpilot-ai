"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { MailIcon, RefreshCwIcon, UnplugIcon } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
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
import { SelectField, TextField } from "@/components/forms/fields";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { errorMessage } from "@/lib/api/client";
import {
  CANCEL_REASONS,
  type GmailStatus,
  useFollowUps,
  useGmailMutations,
  useGmailStatus,
} from "@/lib/api/gmail";

const CONNECT_ERRORS: Record<string, string> = {
  denied: "You cancelled the Google sign-in.",
  missing: "Google did not return an authorization code.",
  bad_state: "That sign-in link was invalid or already used. Try connecting again.",
  state_expired: "The sign-in took too long. Try connecting again.",
  scope_missing: "Gmail sending permission was not granted, so Gmail was not connected.",
  gmail_auth_failed: "Google refused the sign-in. Try again.",
};

export function GmailView() {
  const signedIn = useSignedIn();
  const params = useSearchParams();
  const status = useGmailStatus();
  const m = useGmailMutations();
  const connectError = params.get("error");
  return (
    <div className="grid gap-5">
      <PageHeader
        title="Gmail"
        description="Send emails you approved from your own Gmail, read replies and prepare follow-ups for your review."
      />
      <PreviewNotice />
      {params.get("connected") ? (
        <p role="status" className="rounded-lg border p-3 text-sm">
          Gmail connected.
        </p>
      ) : null}
      {connectError ? (
        <p
          role="alert"
          className="rounded-lg border border-destructive p-3 text-sm text-destructive"
        >
          {CONNECT_ERRORS[connectError] ?? "Gmail could not be connected. Try again."}
        </p>
      ) : null}
      {signedIn && status.isPending ? <LoadingRows /> : null}
      {status.isError ? <ErrorState error={status.error} /> : null}
      <Card>
        <CardHeader>
          <CardTitle className="flex flex-wrap items-center gap-2">
            Connection
            {status.data ? (
              <Badge variant={status.data.status === "connected" ? "default" : "outline"}>
                {status.data.status}
              </Badge>
            ) : null}
          </CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 text-sm">
          {status.data && !status.data.configured ? (
            <p className="text-muted-foreground">
              Gmail is not set up on the server yet (Google OAuth client ID, secret and redirect
              URI).
            </p>
          ) : null}
          {status.data?.status === "connected" ? (
            <>
              <p>
                Sending as <strong>{status.data.email}</strong>. Last checked for replies:{" "}
                {status.data.last_synced_at
                  ? new Date(status.data.last_synced_at).toLocaleString()
                  : "never"}
                .
              </p>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" disabled={m.sync.isPending} onClick={() => m.sync.mutate()}>
                  <RefreshCwIcon /> {m.sync.isPending ? "Checking…" : "Check for replies"}
                </Button>
                <ConfirmButton
                  trigger={
                    <Button size="sm" variant="outline">
                      <UnplugIcon /> Disconnect
                    </Button>
                  }
                  title="Disconnect Gmail?"
                  description="CareerPilot deletes its stored Gmail tokens and asks Google to revoke access. Your sent emails and conversations stay."
                  confirmLabel="Disconnect"
                  onConfirm={() => m.disconnect.mutateAsync()}
                />
              </div>
              {m.sync.data ? (
                <p className="text-muted-foreground">
                  Checked {m.sync.data.threads ?? 0} conversations: {m.sync.data.new_replies ?? 0}{" "}
                  new replies, {m.sync.data.drafted ?? 0} follow-ups waiting for review.
                </p>
              ) : null}
            </>
          ) : (
            <div className="grid gap-2">
              <p className="text-muted-foreground">
                CareerPilot asks Google only for permission to send email and to read messages, so
                it can find replies in conversations you started. It never sends anything you have
                not approved, and adds no tracking pixels.
              </p>
              <Button
                className="w-fit"
                disabled={!status.data?.configured || m.connect.isPending}
                onClick={() => m.connect.mutate()}
              >
                <MailIcon /> Connect Gmail
              </Button>
            </div>
          )}
          {m.connect.error || m.sync.error || m.disconnect.error ? (
            <p role="alert" className="text-destructive">
              {errorMessage(m.connect.error ?? m.sync.error ?? m.disconnect.error)}
            </p>
          ) : null}
        </CardContent>
      </Card>
      {status.data ? (
        <SendingSettings key={JSON.stringify(status.data)} status={status.data} />
      ) : null}
      <FollowUps />
    </div>
  );
}

function SendingSettings({ status }: { status: GmailStatus }) {
  const m = useGmailMutations();
  const [limit, setLimit] = useState(String(status.daily_limit));
  const parsed = Number(limit);
  const valid = Number.isInteger(parsed) && parsed >= 1 && parsed <= status.hard_cap;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Sending limits</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4 text-sm">
        <p>
          Sent today: <strong>{status.sent_today}</strong> of {status.daily_limit}. The server never
          allows more than {status.hard_cap} a day.
        </p>
        <label className="flex items-center gap-3">
          <Switch
            checked={status.sending_paused}
            onCheckedChange={(checked) => m.settings.mutate({ sending_paused: checked })}
          />
          Pause all sending
        </label>
        <div className="grid items-end gap-4 sm:grid-cols-3">
          <TextField
            label="Emails per day"
            type="number"
            value={limit}
            onChange={setLimit}
            hint={`1 to ${status.hard_cap}`}
          />
          <SelectField
            label="Follow up after"
            value={String(status.follow_up_delay_days)}
            options={[5, 6, 7].map((d) => ({ value: String(d), label: `${d} business days` }))}
            onChange={(v) => m.settings.mutate({ follow_up_delay_days: Number(v) })}
          />
          <SelectField
            label="Follow-ups per contact"
            value={String(status.max_follow_ups)}
            options={[0, 1, 2].map((n) => ({ value: String(n), label: n ? String(n) : "None" }))}
            onChange={(v) => m.settings.mutate({ max_follow_ups: Number(v) })}
          />
        </div>
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            disabled={!valid || parsed === status.daily_limit}
            onClick={() => m.settings.mutate({ daily_send_limit: parsed })}
          >
            Save daily limit
          </Button>
          <SaveStatus pending={m.settings.isPending} error={m.settings.error} saved={false} />
        </div>
        <p className="text-muted-foreground">
          A follow-up is only ever prepared as a draft in the Review Queue. It is cancelled
          automatically if they reply, decline, bounce or are marked Do Not Contact.
        </p>
      </CardContent>
    </Card>
  );
}

function FollowUps() {
  const signedIn = useSignedIn();
  const followUps = useFollowUps();
  const m = useGmailMutations();
  const rows = followUps.data ?? [];
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center justify-between gap-2">
          Follow-ups
          <Button
            size="sm"
            variant="outline"
            disabled={!signedIn || m.prepare.isPending}
            onClick={() => m.prepare.mutate()}
          >
            Prepare due follow-ups
          </Button>
        </CardTitle>
      </CardHeader>
      <CardContent className="grid gap-2 text-sm">
        {m.prepare.data ? (
          <p className="text-muted-foreground">
            {m.prepare.data.drafted ?? 0} drafted for review, {m.prepare.data.cancelled ?? 0}{" "}
            cancelled.
          </p>
        ) : null}
        {followUps.isError ? <ErrorState error={followUps.error} /> : null}
        {rows.length === 0 ? (
          <EmptyState icon={MailIcon} title="No follow-ups yet">
            One is scheduled when you send a first email.
          </EmptyState>
        ) : (
          <ul className="grid gap-2">
            {rows.map((f) => (
              <li
                key={f.id}
                className="flex flex-wrap items-center justify-between gap-2 border-b pb-2"
              >
                <span>
                  {f.contact_name} · follow-up {f.sequence}
                  <span className="block text-xs text-muted-foreground">
                    {f.status === "cancelled"
                      ? `Cancelled: ${CANCEL_REASONS[f.cancel_reason ?? ""] ?? f.cancel_reason ?? ""}`
                      : `Due ${new Date(f.due_at).toLocaleDateString()}`}
                  </span>
                </span>
                <span className="flex items-center gap-2">
                  <Badge variant="outline">{f.status}</Badge>
                  {f.draft_id && f.status === "drafted" ? (
                    <Link className="underline" href={`/review?draft=${f.draft_id}`}>
                      Review
                    </Link>
                  ) : null}
                  <Link className="underline" href={`/conversations?c=${f.conversation_id}`}>
                    Conversation
                  </Link>
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

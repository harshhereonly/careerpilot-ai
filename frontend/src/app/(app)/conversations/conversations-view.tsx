"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { MessagesSquareIcon } from "lucide-react";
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
import { SelectField } from "@/components/forms/fields";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { errorMessage } from "@/lib/api/client";
import {
  CANCEL_REASONS,
  CLASSIFICATIONS,
  type ConversationDetail,
  useConversation,
  useConversations,
  useGmailMutations,
} from "@/lib/api/gmail";

const STATUS_OPTIONS = [
  { value: "open", label: "Waiting for a reply" },
  { value: "replied", label: "Replied" },
  { value: "bounced", label: "Bounced" },
  { value: "closed", label: "Closed" },
];

export function ConversationsView() {
  const signedIn = useSignedIn();
  const params = useSearchParams();
  const [status, setStatus] = useState("");
  const [open, setOpen] = useState<string | null>(params.get("c"));
  const conversations = useConversations(status);
  const rows = conversations.data ?? [];
  return (
    <div className="grid gap-5">
      <PageHeader
        title="Email Conversations"
        description="Every email you sent through Gmail, with replies and what happens next."
      />
      <PreviewNotice />
      <div className="max-w-xs">
        <SelectField
          label="Show"
          value={status}
          options={STATUS_OPTIONS}
          placeholder="All conversations"
          onChange={setStatus}
        />
      </div>
      {signedIn && conversations.isPending ? <LoadingRows /> : null}
      {conversations.isError ? <ErrorState error={conversations.error} /> : null}
      {rows.length === 0 && !conversations.isPending ? (
        <EmptyState icon={MessagesSquareIcon} title="No conversations yet">
          Approve an email in the{" "}
          <Link className="underline" href="/review">
            Review Queue
          </Link>{" "}
          and send it from Gmail to start one.
        </EmptyState>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
        <ul className="grid content-start gap-2">
          {rows.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                onClick={() => setOpen(c.id)}
                className={`grid w-full gap-1 rounded-lg border p-3 text-left text-sm ${open === c.id ? "border-primary" : ""}`}
              >
                <span className="font-medium">{c.contact_name}</span>
                <span className="truncate text-muted-foreground">{c.subject}</span>
                <span className="flex flex-wrap gap-1">
                  <Badge
                    variant={
                      c.status === "replied"
                        ? "default"
                        : c.status === "bounced"
                          ? "destructive"
                          : "outline"
                    }
                  >
                    {STATUS_OPTIONS.find((o) => o.value === c.status)?.label ?? c.status}
                  </Badge>
                  {c.last_classification ? (
                    <Badge variant="secondary">{CLASSIFICATIONS[c.last_classification]}</Badge>
                  ) : null}
                  <Badge variant="outline">{c.message_count} messages</Badge>
                </span>
              </button>
            </li>
          ))}
        </ul>
        {open ? <Thread id={open} /> : null}
      </div>
    </div>
  );
}

function Thread({ id }: { id: string }) {
  const conversation = useConversation(id);
  if (conversation.isPending) return <LoadingRows rows={5} />;
  if (conversation.isError) return <ErrorState error={conversation.error} />;
  return <ThreadBody conversation={conversation.data} />;
}

function ThreadBody({ conversation }: { conversation: ConversationDetail }) {
  const { reclassify } = useGmailMutations();
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          {conversation.subject}{" "}
          <span className="text-sm font-normal text-muted-foreground">
            with {conversation.contact_name}
          </span>
        </CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4 text-sm">
        <ol className="grid gap-3">
          {conversation.messages.map((message) => (
            <li
              key={message.id}
              className={`grid gap-2 rounded-lg border p-3 ${message.direction === "inbound" ? "bg-muted/40" : ""}`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                <span>
                  {message.direction === "outbound" ? "You" : message.from_address} ·{" "}
                  {message.sent_at ? new Date(message.sent_at).toLocaleString() : ""}
                </span>
                {message.direction === "inbound" ? (
                  <span className="w-44">
                    <SelectField
                      label="Classification"
                      value={message.classification ?? "other"}
                      options={Object.entries(CLASSIFICATIONS).map(([value, label]) => ({
                        value,
                        label,
                      }))}
                      onChange={(value) =>
                        value && reclassify.mutate({ id: message.id, classification: value })
                      }
                    />
                  </span>
                ) : null}
              </div>
              <p className="whitespace-pre-wrap">{message.body_text}</p>
            </li>
          ))}
        </ol>
        {reclassify.error ? (
          <p role="alert" className="text-destructive">
            {errorMessage(reclassify.error)}
          </p>
        ) : null}
        <p className="text-xs text-muted-foreground">
          Classifications are rule-based guesses. Changing one to Unsubscribe or Bounced marks the
          contact Do Not Contact and cancels follow-ups.
        </p>
        {conversation.follow_ups.length ? (
          <section className="grid gap-1">
            <h3 className="font-medium">Follow-ups</h3>
            {conversation.follow_ups.map((f) => (
              <p key={f.sequence}>
                Follow-up {f.sequence}:{" "}
                {f.status === "cancelled"
                  ? `cancelled because ${CANCEL_REASONS[f.cancel_reason ?? ""] ?? f.cancel_reason}`
                  : f.status === "pending"
                    ? `prepared for review on ${new Date(f.due_at).toLocaleDateString()}`
                    : f.status}
                {f.draft_id && f.status === "drafted" ? (
                  <>
                    {" · "}
                    <Link className="underline" href={`/review?draft=${f.draft_id}`}>
                      Review it
                    </Link>
                  </>
                ) : null}
              </p>
            ))}
          </section>
        ) : null}
      </CardContent>
    </Card>
  );
}

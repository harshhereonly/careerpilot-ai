"use client";

import { BanIcon, MailSearchIcon, ShieldCheckIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";

import { ConfirmButton } from "@/components/common/confirm";
import { ErrorState, LoadingRows, SaveStatus } from "@/components/common/states";
import { EmailStatusBadge } from "@/components/contacts/email-status";
import { SelectField, TextAreaField, TextField } from "@/components/forms/fields";
import { TagInput } from "@/components/forms/tag-input";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { errorMessage } from "@/lib/api/client";
import {
  CONTACT_STATUS_LABELS,
  useContact,
  useContactMutations,
  useDiscoveryUsage,
  useEmailDiscovery,
  type ContactCreated,
} from "@/lib/api/contacts";

const STATUS_OPTIONS = Object.entries(CONTACT_STATUS_LABELS)
  .filter(([value]) => value !== "do_not_contact")
  .map(([value, label]) => ({ value, label }));
const REASONS = [
  { value: "manual", label: "My decision" },
  { value: "opt_out", label: "They asked not to be contacted" },
  { value: "bounce", label: "Email bounced" },
  { value: "complaint", label: "They complained" },
];

export function ContactSheet({ id, onClose }: { id: string | null; onClose: () => void }) {
  return (
    <Sheet open={Boolean(id)} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="w-full overflow-y-auto data-[side=right]:sm:max-w-xl">
        {id ? <Body id={id} onDeleted={onClose} /> : null}
      </SheetContent>
    </Sheet>
  );
}

function Body({ id, onDeleted }: { id: string; onDeleted: () => void }) {
  const contact = useContact(id);
  if (contact.isPending) return <LoadingRows />;
  if (contact.isError) return <ErrorState error={contact.error} />;
  return <Editor key={contact.data.updated_at} contact={contact.data} onDeleted={onDeleted} />;
}

function Editor({ contact, onDeleted }: { contact: ContactCreated; onDeleted: () => void }) {
  const { update, remove, doNotContact, allow } = useContactMutations();
  const discovery = useEmailDiscovery();
  const usage = useDiscoveryUsage();
  const [form, setForm] = useState({
    full_name: contact.full_name,
    title: contact.title ?? "",
    email: contact.email ?? "",
    company_name: contact.company_name ?? "",
    phone: contact.phone ?? "",
    notes: contact.notes ?? "",
  });
  const [tags, setTags] = useState(contact.tags);
  const [reason, setReason] = useState("manual");
  const set = (name: keyof typeof form) => (value: string) =>
    setForm((f) => ({ ...f, [name]: value }));
  const lookups = usage.data?.configured;
  const error =
    doNotContact.error ??
    allow.error ??
    discovery.find.error ??
    discovery.verify.error ??
    remove.error;

  const save = () => {
    const body: { id: string } & Record<string, unknown> = {
      id: contact.id,
      full_name: form.full_name.trim(),
      tags,
      notes: form.notes,
    };
    if (form.title.trim()) body.title = form.title.trim();
    if (form.phone.trim()) body.phone = form.phone.trim();
    if (form.email.trim() !== (contact.email ?? "")) {
      if (form.email.trim()) body.email = form.email.trim();
      else body.clear_email = true;
    }
    if (form.company_name.trim() !== (contact.company_name ?? "")) {
      if (form.company_name.trim()) body.company_name = form.company_name.trim();
      else body.clear_company = true;
    }
    update.mutate(body);
  };

  return (
    <div className="grid gap-5 p-4">
      <SheetHeader className="p-0">
        <SheetTitle>{contact.full_name}</SheetTitle>
        <SheetDescription>
          Source: {contact.sources.join(", ") || "manual"}
          {contact.email_source ? ` · email from ${contact.email_source}` : ""}
        </SheetDescription>
      </SheetHeader>
      <div className="flex flex-wrap gap-1.5">
        {contact.email ? (
          <EmailStatusBadge status={contact.email_status} />
        ) : (
          <Badge variant="outline">No email</Badge>
        )}
        {contact.do_not_contact ? (
          <Badge variant="destructive">Do not contact ({contact.do_not_contact_reason})</Badge>
        ) : null}
      </div>
      {contact.possible_duplicates.length ? (
        <p className="rounded-lg border p-3 text-sm">
          Possible duplicate:{" "}
          {contact.possible_duplicates
            .map((d) => `${d.full_name}${d.company_name ? ` (${d.company_name})` : ""}`)
            .join(", ")}
        </p>
      ) : null}
      {contact.email_status === "invalid" ? (
        <p className="text-sm text-destructive">
          This address failed verification. CareerPilot will not send email to it.
        </p>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="Full name" value={form.full_name} onChange={set("full_name")} />
        <TextField label="Title" value={form.title} onChange={set("title")} />
        <TextField label="Email" type="email" value={form.email} onChange={set("email")} />
        <TextField label="Company" value={form.company_name} onChange={set("company_name")} />
        <TextField label="Phone" value={form.phone} onChange={set("phone")} />
        {!contact.do_not_contact ? (
          <SelectField
            label="Status"
            value={contact.status}
            options={STATUS_OPTIONS}
            onChange={(v) => v && update.mutate({ id: contact.id, status: v })}
          />
        ) : null}
      </div>
      {contact.profile_url ? (
        <p className="text-sm">
          Profile:{" "}
          <a
            href={contact.profile_url}
            target="_blank"
            rel="noopener noreferrer"
            className="break-all underline"
          >
            {contact.profile_url}
          </a>
        </p>
      ) : null}
      <TagInput label="Tags" value={tags} onChange={setTags} />
      <TextAreaField label="Notes" value={form.notes} onChange={set("notes")} rows={3} />
      <div className="flex flex-wrap items-center gap-2">
        <Button disabled={update.isPending || !form.full_name.trim()} onClick={save}>
          Save
        </Button>
        <SaveStatus pending={update.isPending} error={update.error} saved={update.isSuccess} />
      </div>

      <section className="grid gap-2 rounded-lg border p-3">
        <h3 className="font-medium">Email lookup</h3>
        {!lookups ? (
          <p className="text-sm text-muted-foreground">
            Email lookup is not set up on the server yet (it needs a Hunter.io API key).
          </p>
        ) : (
          <p className="text-xs text-muted-foreground">
            Used today: {usage.data?.used_today} of {usage.data?.daily_limit} lookups.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          {!contact.email ? (
            <Button
              size="sm"
              variant="outline"
              disabled={!lookups || discovery.find.isPending}
              onClick={() => discovery.find.mutate({ contact_id: contact.id })}
            >
              <MailSearchIcon /> Find work email
            </Button>
          ) : (
            <Button
              size="sm"
              variant="outline"
              disabled={!lookups || discovery.verify.isPending}
              onClick={() => discovery.verify.mutate(contact.id)}
            >
              <ShieldCheckIcon /> Verify email
            </Button>
          )}
        </div>
        {discovery.find.data && !discovery.find.data.found ? (
          <p className="text-sm text-muted-foreground">No address found for this person.</p>
        ) : null}
      </section>

      <section className="grid gap-2 rounded-lg border p-3">
        <h3 className="font-medium">Do Not Contact</h3>
        {contact.do_not_contact ? (
          <Button
            size="sm"
            variant="outline"
            className="w-fit"
            disabled={allow.isPending}
            onClick={() => allow.mutate(contact.id)}
          >
            Remove from Do Not Contact
          </Button>
        ) : (
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-56">
              <SelectField
                label="Reason"
                value={reason}
                options={REASONS}
                onChange={(v) => setReason(v || "manual")}
              />
            </div>
            <Button
              size="sm"
              variant="outline"
              disabled={doNotContact.isPending}
              onClick={() => doNotContact.mutate({ id: contact.id, reason })}
            >
              <BanIcon /> Mark Do Not Contact
            </Button>
          </div>
        )}
        <p className="text-xs text-muted-foreground">
          No email or follow-up is ever sent to someone on this list. People who asked not to be
          contacted stay on it.
        </p>
      </section>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(error)}
        </p>
      ) : null}
      <ConfirmButton
        trigger={
          <Button variant="ghost" className="w-fit text-destructive">
            <Trash2Icon /> Delete contact
          </Button>
        }
        title={`Delete ${contact.full_name}?`}
        description="This deletes the contact and their verification history. A Do Not Contact entry for their address stays."
        confirmLabel="Delete"
        onConfirm={() => remove.mutateAsync(contact.id).then(onDeleted)}
      />
    </div>
  );
}

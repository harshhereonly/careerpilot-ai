"use client";

import Link from "next/link";
import { useState } from "react";

import { TextAreaField, TextField } from "@/components/forms/fields";
import { TagInput } from "@/components/forms/tag-input";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, errorMessage } from "@/lib/api/client";
import { useContactMutations } from "@/lib/api/contacts";

const EMPTY = {
  full_name: "",
  title: "",
  email: "",
  company_name: "",
  profile_url: "",
  phone: "",
  notes: "",
};

export function ContactForm({ onDone }: { onDone: (createdId?: string) => void }) {
  const [form, setForm] = useState(EMPTY);
  const [tags, setTags] = useState<string[]>([]);
  const { create } = useContactMutations();
  const set = (name: keyof typeof EMPTY) => (value: string) =>
    setForm((f) => ({ ...f, [name]: value }));
  const duplicateId =
    create.error instanceof ApiError && create.error.code === "duplicate"
      ? (create.error.details?.[0] as { contact_id?: string } | undefined)?.contact_id
      : undefined;
  const hints = create.data?.possible_duplicates ?? [];

  const submit = () => {
    const body: Record<string, unknown> = { full_name: form.full_name.trim(), tags };
    for (const key of [
      "title",
      "email",
      "company_name",
      "profile_url",
      "phone",
      "notes",
    ] as const) {
      if (form[key].trim()) body[key] = form[key].trim();
    }
    create.mutate(body, {
      onSuccess: (data) => {
        if (data.possible_duplicates.length === 0) onDone(data.id);
      },
    });
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Add a contact</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Full name" value={form.full_name} onChange={set("full_name")} />
          <TextField
            label="Title"
            value={form.title}
            onChange={set("title")}
            placeholder="Engineering manager"
          />
          <TextField label="Email" type="email" value={form.email} onChange={set("email")} />
          <TextField label="Company" value={form.company_name} onChange={set("company_name")} />
          <TextField
            label="Profile link"
            type="url"
            value={form.profile_url}
            onChange={set("profile_url")}
            hint="Saved as a reference only. It is never opened or read automatically."
          />
          <TextField label="Phone" value={form.phone} onChange={set("phone")} />
        </div>
        <TagInput
          label="Tags"
          value={tags}
          onChange={setTags}
          placeholder="Add a tag and press Enter"
        />
        <TextAreaField
          label="Notes"
          value={form.notes}
          onChange={set("notes")}
          rows={3}
          placeholder="Where you met, what you talked about"
        />
        {create.error ? (
          <p role="alert" className="text-sm text-destructive">
            {errorMessage(create.error)}
            {duplicateId ? " Open the existing contact from the list." : ""}
          </p>
        ) : null}
        {hints.length > 0 ? (
          <div className="rounded-lg border p-3 text-sm">
            <p className="font-medium">Saved. This may be the same person as:</p>
            <ul className="list-disc pl-5">
              {hints.map((h) => (
                <li key={h.id}>
                  {h.full_name}
                  {h.company_name ? ` at ${h.company_name}` : ""} ({h.reason})
                </li>
              ))}
            </ul>
            <Button
              size="sm"
              variant="outline"
              className="mt-2"
              onClick={() => onDone(create.data?.id)}
            >
              Keep both
            </Button>
          </div>
        ) : null}
        <div className="flex gap-2">
          <Button disabled={create.isPending || !form.full_name.trim()} onClick={submit}>
            Save contact
          </Button>
          <Button variant="ghost" onClick={() => onDone()}>
            Cancel
          </Button>
          <Link href="/email-discovery" className="ml-auto self-center text-sm underline">
            Find a work email instead
          </Link>
        </div>
      </CardContent>
    </Card>
  );
}

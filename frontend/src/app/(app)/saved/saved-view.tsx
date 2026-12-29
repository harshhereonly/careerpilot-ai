"use client";

import { BookmarkIcon, ExternalLinkIcon, PlusIcon, Trash2Icon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { ConfirmButton } from "@/components/common/confirm";
import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
  PreviewNotice,
} from "@/components/common/states";
import { SelectField, TextAreaField, TextField } from "@/components/forms/fields";
import { ListingSheet } from "@/components/opportunities/listing-sheet";
import { MatchBadge } from "@/components/opportunities/match-badge";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { statusLabel, useApplicationMutations } from "@/lib/api/applications";
import { errorMessage } from "@/lib/api/client";
import { TYPE_LABELS, useMyOpportunities, useOpportunityMutations } from "@/lib/api/opportunities";
import { publicConfig } from "@/lib/config";

const FILTERS = [
  { value: "saved,interested", label: "Saved and interested" },
  { value: "saved", label: "Saved" },
  { value: "interested", label: "Interested" },
  { value: "dismissed", label: "Dismissed" },
];
const TYPES = Object.entries(TYPE_LABELS).map(([value, label]) => ({ value, label }));

export function SavedView() {
  const [filter, setFilter] = useState("saved,interested");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const list = useMyOpportunities(filter.split(","), q);
  const { update, remove } = useOpportunityMutations();
  const { create } = useApplicationMutations();
  const error = update.error ?? remove.error ?? create.error;

  return (
    <div className="grid gap-5">
      <PageHeader
        title="Saved"
        description="Opportunities you saved or marked as interesting, plus any you add yourself."
        actions={
          <Button
            size="sm"
            disabled={!publicConfig.authEnabled}
            onClick={() => setAdding((a) => !a)}
          >
            <PlusIcon /> Add an opportunity
          </Button>
        }
      />
      <PreviewNotice />
      {adding ? <AddForm onDone={() => setAdding(false)} /> : null}
      <div className="grid gap-3 sm:grid-cols-[16rem_1fr]">
        <SelectField
          label="Show"
          value={filter}
          options={FILTERS}
          placeholder="Saved and interested"
          onChange={(v) => setFilter(v || "saved,interested")}
        />
        <div className="grid gap-1.5">
          <label htmlFor="saved-search" className="text-sm font-medium">
            Search
          </label>
          <Input
            id="saved-search"
            placeholder="Title or company"
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(error)}
        </p>
      ) : null}
      {publicConfig.authEnabled && list.isPending ? <LoadingRows /> : null}
      {list.isError ? <ErrorState error={list.error} /> : null}
      {(list.data ?? []).length === 0 && !list.isPending ? (
        <EmptyState icon={BookmarkIcon} title="Nothing saved yet">
          Save listings from the Internships or Jobs pages, or add one you found elsewhere.
        </EmptyState>
      ) : null}
      <ul className="grid gap-3">
        {(list.data ?? []).map((o) => (
          <li key={o.id}>
            <Card>
              <CardContent className="grid gap-2 pt-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="grid gap-0.5">
                    {o.listing_id ? (
                      <button
                        type="button"
                        className="text-left font-medium hover:underline"
                        onClick={() => setOpen(o.listing_id)}
                      >
                        {o.title}
                      </button>
                    ) : (
                      <span className="font-medium">{o.title}</span>
                    )}
                    <span className="text-sm text-muted-foreground">
                      {o.company_name}
                      {o.location ? ` · ${o.location}` : ""}
                    </span>
                  </div>
                  {o.listing_id ? (
                    <MatchBadge score={o.match_score} />
                  ) : (
                    <Badge variant="outline">Added by you</Badge>
                  )}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <Badge>{o.status}</Badge>
                  {o.employment_type ? (
                    <Badge variant="outline">
                      {TYPE_LABELS[o.employment_type] ?? o.employment_type}
                    </Badge>
                  ) : null}
                  {o.application_status ? (
                    <Badge variant="secondary">
                      Application: {statusLabel(o.application_status)}
                    </Badge>
                  ) : null}
                  {o.deadline ? (
                    <Badge variant="outline">
                      Apply by {new Date(o.deadline).toLocaleDateString()}
                    </Badge>
                  ) : null}
                </div>
                {o.notes ? (
                  <p className="text-sm whitespace-pre-line text-muted-foreground">{o.notes}</p>
                ) : null}
                <div className="flex flex-wrap gap-1">
                  {o.url ? (
                    <a
                      href={o.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={buttonVariants({ size: "sm", variant: "ghost" })}
                    >
                      <ExternalLinkIcon /> Open
                    </a>
                  ) : null}
                  {o.status !== "interested" ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => update.mutate({ id: o.id, status: "interested" })}
                    >
                      Mark interested
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => update.mutate({ id: o.id, status: "saved" })}
                    >
                      Back to saved
                    </Button>
                  )}
                  {o.application_id ? (
                    <Link
                      href="/applications"
                      className={buttonVariants({ size: "sm", variant: "secondary" })}
                    >
                      View application
                    </Link>
                  ) : (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => create.mutate({ opportunity_id: o.id })}
                    >
                      Track application
                    </Button>
                  )}
                  <NotesButton id={o.id} notes={o.notes} />
                  {!o.application_id ? (
                    <ConfirmButton
                      trigger={
                        <Button size="sm" variant="ghost" className="text-destructive">
                          <Trash2Icon /> Remove
                        </Button>
                      }
                      title="Remove this opportunity?"
                      description={
                        o.listing_id
                          ? "It leaves your saved list. The listing itself stays available."
                          : "This deletes the opportunity you added."
                      }
                      confirmLabel="Remove"
                      onConfirm={() =>
                        o.listing_id
                          ? update.mutateAsync({ id: o.id, status: "dismissed" })
                          : remove.mutateAsync(o.id)
                      }
                    />
                  ) : null}
                </div>
              </CardContent>
            </Card>
          </li>
        ))}
      </ul>
      <ListingSheet id={open} onClose={() => setOpen(null)} />
    </div>
  );
}

function NotesButton({ id, notes }: { id: string; notes: string | null }) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(notes ?? "");
  const { update } = useOpportunityMutations();
  if (!editing)
    return (
      <Button size="sm" variant="ghost" onClick={() => setEditing(true)}>
        {notes ? "Edit notes" : "Add notes"}
      </Button>
    );
  return (
    <div className="grid w-full gap-2">
      <TextAreaField label="Notes" value={value} onChange={setValue} rows={3} />
      <div className="flex gap-2">
        <Button
          size="sm"
          disabled={update.isPending}
          onClick={() =>
            update.mutate({ id, notes: value }, { onSuccess: () => setEditing(false) })
          }
        >
          Save notes
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

function AddForm({ onDone }: { onDone: () => void }) {
  const [form, setForm] = useState({
    title: "",
    company_name: "",
    url: "",
    location: "",
    employment_type: "internship",
    deadline: "",
    notes: "",
  });
  const { add } = useOpportunityMutations();
  const set = (name: keyof typeof form) => (value: string) =>
    setForm((f) => ({ ...f, [name]: value }));
  return (
    <Card>
      <CardHeader>
        <CardTitle>Add an opportunity you found elsewhere</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Title" value={form.title} onChange={set("title")} />
          <TextField label="Company" value={form.company_name} onChange={set("company_name")} />
          <TextField
            label="Link"
            type="url"
            value={form.url}
            onChange={set("url")}
            placeholder="https://…"
          />
          <TextField label="Location" value={form.location} onChange={set("location")} />
          <SelectField
            label="Type"
            value={form.employment_type}
            options={TYPES}
            onChange={(v) => set("employment_type")(v || "other")}
          />
          <TextField
            label="Deadline"
            type="date"
            value={form.deadline}
            onChange={set("deadline")}
          />
        </div>
        <TextAreaField label="Notes" value={form.notes} onChange={set("notes")} rows={3} />
        <div className="flex flex-wrap items-center gap-2">
          <Button
            disabled={add.isPending || !form.title.trim() || !form.company_name.trim()}
            onClick={() =>
              add.mutate(
                {
                  title: form.title.trim(),
                  company_name: form.company_name.trim(),
                  url: form.url.trim() || null,
                  location: form.location.trim() || null,
                  employment_type: form.employment_type,
                  deadline: form.deadline ? new Date(form.deadline).toISOString() : null,
                  notes: form.notes.trim() || null,
                },
                { onSuccess: onDone },
              )
            }
          >
            Save opportunity
          </Button>
          <Button variant="ghost" onClick={onDone}>
            Cancel
          </Button>
          {add.error ? (
            <span role="alert" className="text-sm text-destructive">
              {errorMessage(add.error)}
            </span>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}

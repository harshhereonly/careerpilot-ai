"use client";

import { Building2Icon, ExternalLinkIcon, PlusIcon, SearchIcon, Trash2Icon } from "lucide-react";
import Link from "next/link";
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
import { TextAreaField, TextField } from "@/components/forms/fields";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { errorMessage } from "@/lib/api/client";
import {
  useCompanies,
  useCompanyMutations,
  useContacts,
  useResearch,
  useResearchMutations,
  useResearchStatus,
  type Company,
  type Research,
} from "@/lib/api/contacts";
import { publicConfig } from "@/lib/config";

export function CompaniesView() {
  const [q, setQ] = useState("");
  const [adding, setAdding] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const companies = useCompanies(q || undefined);
  const selected = companies.data?.find((c) => c.id === open) ?? null;

  return (
    <div className="grid gap-5">
      <PageHeader
        title="Companies"
        description="Companies you track, with research gathered from cited web sources."
        actions={
          <Button
            size="sm"
            disabled={!publicConfig.authEnabled}
            onClick={() => setAdding((a) => !a)}
          >
            <PlusIcon /> Add company
          </Button>
        }
      />
      <PreviewNotice />
      {adding ? <AddCompany onDone={() => setAdding(false)} /> : null}
      <Input
        placeholder="Search companies"
        aria-label="Search companies"
        onChange={(e) => setQ(e.target.value)}
      />
      {publicConfig.authEnabled && companies.isPending ? <LoadingRows /> : null}
      {companies.isError ? <ErrorState error={companies.error} /> : null}
      {companies.data?.length === 0 ? (
        <EmptyState icon={Building2Icon} title="No companies yet">
          Companies are added when you save contacts, or add one here.
        </EmptyState>
      ) : null}
      <ul className="grid gap-2 sm:grid-cols-2">
        {(companies.data ?? []).map((c) => (
          <li key={c.id}>
            <Card className="h-full">
              <CardContent className="pt-4">
                <button
                  type="button"
                  className="grid w-full gap-1 text-left"
                  onClick={() => setOpen(c.id)}
                >
                  <span className="font-medium hover:underline">{c.name}</span>
                  <span className="text-sm text-muted-foreground">
                    {[c.domain, c.industry, c.location].filter(Boolean).join(" · ") ||
                      "No details yet"}
                  </span>
                  <span className="flex gap-1.5">
                    <Badge variant="outline">{c.contact_count} contacts</Badge>
                    {c.last_researched_at ? (
                      <Badge variant="secondary">
                        Researched {new Date(c.last_researched_at).toLocaleDateString()}
                      </Badge>
                    ) : null}
                  </span>
                </button>
              </CardContent>
            </Card>
          </li>
        ))}
      </ul>
      <Sheet open={Boolean(selected)} onOpenChange={(o) => !o && setOpen(null)}>
        <SheetContent className="w-full overflow-y-auto data-[side=right]:sm:max-w-2xl">
          {selected ? (
            <CompanyDetail
              key={selected.updated_at}
              company={selected}
              onDeleted={() => setOpen(null)}
            />
          ) : null}
        </SheetContent>
      </Sheet>
    </div>
  );
}

function AddCompany({ onDone }: { onDone: () => void }) {
  const [form, setForm] = useState({ name: "", domain: "", location: "" });
  const { create } = useCompanyMutations();
  return (
    <Card>
      <CardHeader>
        <CardTitle>Add a company</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField
            label="Name"
            value={form.name}
            onChange={(v) => setForm((f) => ({ ...f, name: v }))}
          />
          <TextField
            label="Domain"
            value={form.domain}
            onChange={(v) => setForm((f) => ({ ...f, domain: v }))}
            placeholder="company.com"
          />
          <TextField
            label="Location"
            value={form.location}
            onChange={(v) => setForm((f) => ({ ...f, location: v }))}
          />
        </div>
        <div className="flex items-center gap-2">
          <Button
            disabled={!form.name.trim() || create.isPending}
            onClick={() =>
              create.mutate(
                {
                  name: form.name.trim(),
                  domain: form.domain.trim().toLowerCase() || null,
                  location: form.location.trim() || null,
                },
                { onSuccess: onDone },
              )
            }
          >
            Save company
          </Button>
          <Button variant="ghost" onClick={onDone}>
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

function CompanyDetail({ company, onDeleted }: { company: Company; onDeleted: () => void }) {
  const { update, remove } = useCompanyMutations();
  const contacts = useContacts({ company_id: company.id });
  const [form, setForm] = useState({
    name: company.name,
    domain: company.domain ?? "",
    website: company.website ?? "",
    industry: company.industry ?? "",
    size: company.size ?? "",
    location: company.location ?? "",
    description: company.description ?? "",
    notes: company.notes ?? "",
  });
  const set = (name: keyof typeof form) => (value: string) =>
    setForm((f) => ({ ...f, [name]: value }));
  const save = () => {
    const body: { id: string } & Record<string, unknown> = {
      id: company.id,
      name: form.name.trim(),
    };
    for (const [key, value] of Object.entries(form))
      if (key !== "name") body[key] = value.trim() || null;
    update.mutate(body);
  };

  return (
    <div className="grid gap-5 p-4">
      <SheetHeader className="p-0">
        <SheetTitle>{company.name}</SheetTitle>
        <SheetDescription>{company.domain ?? "No domain yet"}</SheetDescription>
      </SheetHeader>
      <ResearchPanel company={company} />
      <section className="grid gap-4">
        <h3 className="font-medium">Details you entered</h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Name" value={form.name} onChange={set("name")} />
          <TextField
            label="Domain"
            value={form.domain}
            onChange={set("domain")}
            placeholder="company.com"
          />
          <TextField label="Website" type="url" value={form.website} onChange={set("website")} />
          <TextField label="Industry" value={form.industry} onChange={set("industry")} />
          <TextField label="Size" value={form.size} onChange={set("size")} />
          <TextField label="Location" value={form.location} onChange={set("location")} />
        </div>
        <TextAreaField
          label="Description"
          value={form.description}
          onChange={set("description")}
          rows={3}
        />
        <TextAreaField label="Notes" value={form.notes} onChange={set("notes")} rows={3} />
        <div className="flex flex-wrap items-center gap-2">
          <Button disabled={update.isPending || !form.name.trim()} onClick={save}>
            Save
          </Button>
          <SaveStatus pending={update.isPending} error={update.error} saved={update.isSuccess} />
          <ConfirmButton
            trigger={
              <Button variant="ghost" className="ml-auto text-destructive">
                <Trash2Icon /> Delete
              </Button>
            }
            title={`Delete ${company.name}?`}
            description="Its research is deleted. Contacts stay, without a company."
            confirmLabel="Delete"
            onConfirm={() => remove.mutateAsync(company.id).then(onDeleted)}
          />
        </div>
      </section>
      <section className="grid gap-2">
        <h3 className="font-medium">Contacts here</h3>
        {(contacts.data ?? []).length === 0 ? (
          <p className="text-sm text-muted-foreground">None yet.</p>
        ) : null}
        <ul className="grid gap-1 text-sm">
          {(contacts.data ?? []).map((c) => (
            <li key={c.id}>
              {c.full_name}
              {c.title ? ` · ${c.title}` : ""}
              {c.email ? ` · ${c.email}` : ""}
            </li>
          ))}
        </ul>
        <Link href="/email-discovery" className="text-sm underline">
          Find people at {company.name}
        </Link>
      </section>
    </div>
  );
}

function ResearchPanel({ company }: { company: Company }) {
  const status = useResearchStatus();
  const research = useResearch(company.id);
  const { run, remove } = useResearchMutations(company.id);
  const latest = research.data?.[0];
  return (
    <section className="grid gap-3 rounded-lg border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-medium">Research</h3>
        <Button
          size="sm"
          variant="outline"
          disabled={!status.data?.configured || run.isPending}
          onClick={() => run.mutate()}
        >
          <SearchIcon />{" "}
          {run.isPending ? "Researching…" : latest ? "Research again" : "Research this company"}
        </Button>
      </div>
      {status.data && !status.data.configured ? (
        <p className="text-sm text-muted-foreground">
          Research is not set up on the server yet (it needs a Tavily or Serper API key).
        </p>
      ) : null}
      {status.data?.configured && !status.data.ai_summaries ? (
        <p className="text-xs text-muted-foreground">
          AI summaries are off, so you will see the sources only.
        </p>
      ) : null}
      {run.error ? (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(run.error)}
        </p>
      ) : null}
      {latest ? (
        <ResearchResult research={latest} onDelete={() => remove.mutate(latest.id)} />
      ) : null}
    </section>
  );
}

function ResearchResult({ research, onDelete }: { research: Research; onDelete: () => void }) {
  const cite = (sources: number[]) => sources.map((n) => `[${n}]`).join("");
  return (
    <div className="grid gap-3 text-sm">
      <p className="text-xs text-muted-foreground">
        Gathered {new Date(research.researched_at).toLocaleString()} via {research.provider}
        {research.raw.model ? `, summarised by ${research.raw.model}` : ""}. Every statement links
        to its source; check them before you rely on them.
      </p>
      {research.raw.ai_error ? (
        <p className="text-xs text-muted-foreground">
          Summary unavailable: {research.raw.ai_error}
        </p>
      ) : null}
      {research.raw.facts.length ? (
        <ul className="list-disc space-y-1 pl-5">
          {research.raw.facts.map((f) => (
            <li key={f.text}>
              {f.text} <span className="text-muted-foreground">{cite(f.sources)}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {research.raw.talking_points.length ? (
        <div>
          <p className="font-medium">Possible talking points</p>
          <ul className="list-disc space-y-1 pl-5">
            {research.raw.talking_points.map((f) => (
              <li key={f.text}>
                {f.text} <span className="text-muted-foreground">{cite(f.sources)}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <ol className="grid gap-2">
        {research.sources.map((s) => (
          <li key={s.n} className="grid gap-0.5">
            <a
              href={s.url}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium underline"
            >
              [{s.n}] {s.title} <ExternalLinkIcon className="inline size-3" />
            </a>
            <span className="text-xs text-muted-foreground">
              {s.domain}
              {s.published ? ` · published ${s.published}` : ""}
            </span>
            <span className="text-xs">{s.snippet.slice(0, 280)}</span>
          </li>
        ))}
      </ol>
      {research.sources.length === 0 ? (
        <p className="text-muted-foreground">The search returned no sources.</p>
      ) : null}
      <Button size="sm" variant="ghost" className="w-fit" onClick={onDelete}>
        Delete this research
      </Button>
    </div>
  );
}

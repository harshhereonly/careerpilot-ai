"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { MailSearchIcon, SearchIcon, ShieldCheckIcon } from "lucide-react";
import { useState } from "react";

import { EmptyState, PageHeader, PreviewNotice } from "@/components/common/states";
import { EmailStatusBadge } from "@/components/contacts/email-status";
import { SelectField, TextField } from "@/components/forms/fields";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { errorMessage } from "@/lib/api/client";
import {
  useCompanies,
  useContacts,
  useDiscoveryUsage,
  useEmailDiscovery,
  type Candidate,
} from "@/lib/api/contacts";

export function EmailDiscoveryView() {
  const signedIn = useSignedIn();
  const usage = useDiscoveryUsage();
  const companies = useCompanies();
  const discovery = useEmailDiscovery();
  const [companyId, setCompanyId] = useState("");
  const [domain, setDomain] = useState("");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const result = discovery.domainSearch.data;
  const configured = usage.data?.configured;
  const noEmail = useContacts({ email_status: "unknown" });
  const unverified = useContacts({ email_status: "unverified" });
  const error =
    discovery.domainSearch.error ??
    discovery.save.error ??
    discovery.find.error ??
    discovery.verify.error;

  const toggle = (email: string) =>
    setPicked((p) => {
      const next = new Set(p);
      if (next.has(email)) next.delete(email);
      else next.add(email);
      return next;
    });

  const save = () => {
    if (!result) return;
    const candidates = result.candidates
      .filter((c) => picked.has(c.email))
      .map((c: Candidate) => ({
        email: c.email,
        first_name: c.first_name,
        last_name: c.last_name,
        position: c.position,
        status: c.status,
        confidence: c.confidence,
      }));
    discovery.save.mutate(
      {
        company_id: result.company_id,
        domain: result.company_id ? undefined : result.domain,
        candidates,
      },
      { onSuccess: () => setPicked(new Set()) },
    );
  };

  return (
    <div className="grid gap-5">
      <PageHeader
        title="Email Discovery"
        description="Find and verify work email addresses through an authorized provider. Every lookup is counted against a daily limit."
      />
      <PreviewNotice />
      {signedIn && usage.data ? (
        <Card>
          <CardContent className="flex flex-wrap items-center gap-3 pt-4 text-sm">
            {configured ? (
              <Badge>Provider: {usage.data.provider}</Badge>
            ) : (
              <Badge variant="outline">Not configured</Badge>
            )}
            <span>
              Lookups today: {usage.data.used_today} of {usage.data.daily_limit}
            </span>
            {Object.entries(usage.data.usage).map(([action, n]) => (
              <span key={action} className="text-muted-foreground">
                {action.replace("_", " ")}: {n.last_30_days} in 30 days
              </span>
            ))}
          </CardContent>
        </Card>
      ) : null}
      {signedIn && usage.data && !configured ? (
        <p className="text-sm text-muted-foreground">
          Email lookup needs a Hunter.io API key on the server (HUNTER_API_KEY). Until then you can
          still add emails yourself on Contacts.
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(error)}
        </p>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>People at a company</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4">
          <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
            <SelectField
              label="Company"
              value={companyId}
              options={(companies.data ?? [])
                .filter((c) => c.domain)
                .map((c) => ({ value: c.id, label: `${c.name} (${c.domain})` }))}
              placeholder="Choose a saved company"
              onChange={(v) => setCompanyId(v)}
            />
            <TextField
              label="Or a domain"
              value={domain}
              onChange={setDomain}
              placeholder="company.com"
            />
            <Button
              disabled={
                !configured || discovery.domainSearch.isPending || (!companyId && !domain.trim())
              }
              onClick={() =>
                discovery.domainSearch.mutate(
                  companyId ? { company_id: companyId } : { domain: domain.trim().toLowerCase() },
                )
              }
            >
              <SearchIcon /> Search
            </Button>
          </div>
          {result ? (
            <div className="grid gap-2">
              <p className="text-sm">
                {result.candidates.length} addresses found at {result.organization ?? result.domain}
                . Tick the people you want to save; nothing is saved until you do.
              </p>
              <ul className="divide-y rounded-lg border">
                {result.candidates.map((c) => {
                  const disabled = c.suppressed || Boolean(c.existing_contact_id);
                  return (
                    <li
                      key={c.email}
                      className="flex flex-wrap items-center gap-3 px-3 py-2 text-sm"
                    >
                      <Checkbox
                        checked={picked.has(c.email)}
                        disabled={disabled}
                        onCheckedChange={() => toggle(c.email)}
                        aria-label={`Select ${c.email}`}
                      />
                      <span className="min-w-0 flex-1">
                        <span className="font-medium">
                          {[c.first_name, c.last_name].filter(Boolean).join(" ") || "Unnamed"}
                        </span>
                        {c.position ? ` · ${c.position}` : ""}
                        <span className="block text-muted-foreground">{c.email}</span>
                      </span>
                      <EmailStatusBadge status={c.status} />
                      {c.confidence !== null ? (
                        <Badge variant="outline">{c.confidence}% confidence</Badge>
                      ) : null}
                      {c.existing_contact_id ? (
                        <Badge variant="secondary">Already saved</Badge>
                      ) : null}
                      {c.suppressed ? <Badge variant="destructive">Do not contact</Badge> : null}
                    </li>
                  );
                })}
              </ul>
              <Button
                className="w-fit"
                disabled={picked.size === 0 || discovery.save.isPending}
                onClick={save}
              >
                Save {picked.size} as contacts
              </Button>
              {discovery.save.data ? (
                <p className="text-sm text-muted-foreground">
                  Saved {discovery.save.data.created.length}
                  {discovery.save.data.skipped.length
                    ? `, skipped ${discovery.save.data.skipped.length} already saved`
                    : ""}
                  .
                </p>
              ) : null}
            </div>
          ) : null}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Contacts without an email</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2">
            {(noEmail.data ?? []).filter((c) => !c.email).length === 0 ? (
              <EmptyState icon={MailSearchIcon} title="Nobody is missing an email" />
            ) : null}
            {(noEmail.data ?? [])
              .filter((c) => !c.email)
              .slice(0, 20)
              .map((c) => (
                <div key={c.id} className="flex items-center justify-between gap-2 text-sm">
                  <span>
                    {c.full_name}
                    {c.company_name ? ` · ${c.company_name}` : ""}
                  </span>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={!configured || !c.company_domain || discovery.find.isPending}
                    onClick={() => discovery.find.mutate({ contact_id: c.id })}
                  >
                    {c.company_domain ? "Find" : "Needs company domain"}
                  </Button>
                </div>
              ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Emails to verify</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2">
            {(unverified.data ?? []).length === 0 ? (
              <EmptyState icon={ShieldCheckIcon} title="Nothing waiting for verification" />
            ) : null}
            {(unverified.data ?? []).slice(0, 20).map((c) => (
              <div key={c.id} className="flex items-center justify-between gap-2 text-sm">
                <span className="min-w-0 truncate">
                  {c.full_name} · {c.email}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={!configured || discovery.verify.isPending}
                  onClick={() => discovery.verify.mutate(c.id)}
                >
                  Verify
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
      <p className="text-xs text-muted-foreground">
        Statuses: Verified (the mail server accepts the address), Likely valid (the server accepts
        every address, so it cannot be confirmed), Unverified (not checked yet), Invalid (rejected,
        never emailed), Unknown (no answer).
      </p>
    </div>
  );
}

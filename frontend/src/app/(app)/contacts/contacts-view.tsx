"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { BanIcon, PlusIcon, UploadIcon, UsersIcon } from "lucide-react";
import { useState } from "react";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
  PreviewNotice,
} from "@/components/common/states";
import { ContactForm } from "@/components/contacts/contact-form";
import { ContactSheet } from "@/components/contacts/contact-sheet";
import { EmailStatusBadge } from "@/components/contacts/email-status";
import { ImportPanel } from "@/components/contacts/import-panel";
import { SuppressionPanel } from "@/components/contacts/suppression-panel";
import { SelectField } from "@/components/forms/fields";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  CONTACT_STATUS_LABELS,
  EMAIL_STATUS_LABELS,
  useContacts,
  type ContactFilters,
} from "@/lib/api/contacts";

const STATUS_OPTIONS = Object.entries(CONTACT_STATUS_LABELS).map(([value, label]) => ({
  value,
  label,
}));
const EMAIL_OPTIONS = Object.entries(EMAIL_STATUS_LABELS).map(([value, label]) => ({
  value,
  label,
}));

export function ContactsView() {
  const signedIn = useSignedIn();
  const [filters, setFilters] = useState<ContactFilters>({});
  const [panel, setPanel] = useState<"add" | "import" | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const contacts = useContacts(filters);
  const set = (patch: ContactFilters) => setFilters((f) => ({ ...f, ...patch }));

  return (
    <div className="grid gap-5">
      <PageHeader
        title="Contacts"
        description="People you found yourself or imported with permission. Each one shows where it came from."
        actions={
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={!signedIn}
              onClick={() => setPanel(panel === "import" ? null : "import")}
            >
              <UploadIcon /> Import CSV
            </Button>
            <Button
              size="sm"
              disabled={!signedIn}
              onClick={() => setPanel(panel === "add" ? null : "add")}
            >
              <PlusIcon /> Add contact
            </Button>
          </div>
        }
      />
      <PreviewNotice />
      {panel === "add" ? (
        <ContactForm
          onDone={(id) => {
            setPanel(null);
            if (id) setOpen(id);
          }}
        />
      ) : null}
      {panel === "import" ? <ImportPanel onDone={() => setPanel(null)} /> : null}
      <Tabs defaultValue="all">
        <TabsList>
          <TabsTrigger value="all">All contacts</TabsTrigger>
          <TabsTrigger value="dnc">
            <BanIcon /> Do Not Contact
          </TabsTrigger>
        </TabsList>
        <TabsContent value="all" className="grid gap-4 pt-3">
          <div className="grid gap-3 sm:grid-cols-[1fr_12rem_12rem]">
            <div className="grid gap-1.5">
              <label htmlFor="contact-search" className="text-sm font-medium">
                Search
              </label>
              <Input
                id="contact-search"
                placeholder="Name, email, title or company"
                onChange={(e) => set({ q: e.target.value || undefined })}
              />
            </div>
            <SelectField
              label="Status"
              value={filters.status ?? ""}
              options={STATUS_OPTIONS}
              placeholder="Any"
              onChange={(v) => set({ status: v || undefined })}
            />
            <SelectField
              label="Email"
              value={filters.email_status ?? ""}
              options={EMAIL_OPTIONS}
              placeholder="Any"
              onChange={(v) => set({ email_status: v || undefined })}
            />
          </div>
          {signedIn && contacts.isPending ? <LoadingRows /> : null}
          {contacts.isError ? <ErrorState error={contacts.error} /> : null}
          {(contacts.data ?? []).length === 0 && !contacts.isPending ? (
            <EmptyState icon={UsersIcon} title="No contacts yet">
              Add someone you met, import a CSV you collected yourself, or find work emails on Email
              Discovery.
            </EmptyState>
          ) : null}
          <ul className="grid gap-2">
            {(contacts.data ?? []).map((c) => (
              <li key={c.id}>
                <Card>
                  <CardContent className="pt-4">
                    <button
                      type="button"
                      className="grid w-full gap-1 text-left"
                      onClick={() => setOpen(c.id)}
                    >
                      <span className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium hover:underline">{c.full_name}</span>
                        <span className="flex gap-1">
                          {c.do_not_contact ? (
                            <Badge variant="destructive">Do not contact</Badge>
                          ) : (
                            <Badge variant="outline">
                              {CONTACT_STATUS_LABELS[c.status] ?? c.status}
                            </Badge>
                          )}
                          {c.email ? (
                            <EmailStatusBadge status={c.email_status} />
                          ) : (
                            <Badge variant="outline">No email</Badge>
                          )}
                        </span>
                      </span>
                      <span className="text-sm text-muted-foreground">
                        {[c.title, c.company_name].filter(Boolean).join(" at ") ||
                          "No title or company"}
                        {c.email ? ` · ${c.email}` : ""}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        Source: {c.sources.join(", ") || "manual"}
                      </span>
                    </button>
                  </CardContent>
                </Card>
              </li>
            ))}
          </ul>
        </TabsContent>
        <TabsContent value="dnc" className="pt-3">
          <SuppressionPanel />
        </TabsContent>
      </Tabs>
      <ContactSheet id={open} onClose={() => setOpen(null)} />
    </div>
  );
}

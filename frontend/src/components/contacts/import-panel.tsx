"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { errorMessage } from "@/lib/api/client";
import { useContactMutations, type ImportResult } from "@/lib/api/contacts";

const OUTCOME: Record<
  string,
  { label: string; variant: "default" | "secondary" | "outline" | "destructive" }
> = {
  new: { label: "Will be added", variant: "default" },
  duplicate: { label: "Duplicate", variant: "secondary" },
  invalid: { label: "Invalid", variant: "destructive" },
  suppressed: { label: "Do not contact", variant: "outline" },
};

export function ImportPanel({ onDone }: { onDone: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [allowed, setAllowed] = useState(false);
  const [preview, setPreview] = useState<ImportResult | null>(null);
  const [done, setDone] = useState<ImportResult | null>(null);
  const { importCsv } = useContactMutations();

  const run = (dryRun: boolean) =>
    file &&
    importCsv.mutate(
      { file, dryRun },
      { onSuccess: (result) => (dryRun ? setPreview(result) : setDone(result)) },
    );

  return (
    <Card>
      <CardHeader>
        <CardTitle>Import contacts from a CSV file</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4">
        <p className="text-sm text-muted-foreground">
          Columns are matched by name: Name (or First name and Last name), Email, Company, Title,
          Domain, Phone, Notes, Tags. Up to 2,000 rows and 1 MB. You see a preview before anything
          is saved.
        </p>
        <input
          type="file"
          accept=".csv,text/csv"
          aria-label="CSV file"
          className="text-sm"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setPreview(null);
            setDone(null);
          }}
        />
        <label className="flex items-start gap-2 text-sm">
          <Checkbox checked={allowed} onCheckedChange={(v) => setAllowed(Boolean(v))} />
          <span>
            I collected these contacts myself (for example people I met or who shared their details
            with me). This is not a purchased, rented or scraped list.
          </span>
        </label>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={!file || !allowed || importCsv.isPending}
            onClick={() => run(true)}
          >
            Preview
          </Button>
          <Button
            disabled={!preview || !allowed || importCsv.isPending || Boolean(done)}
            onClick={() => run(false)}
          >
            Import {preview ? preview.rows.filter((r) => r.outcome === "new").length : ""} contacts
          </Button>
          <Button variant="ghost" onClick={onDone}>
            {done ? "Close" : "Cancel"}
          </Button>
        </div>
        {importCsv.error ? (
          <p role="alert" className="text-sm text-destructive">
            {errorMessage(importCsv.error)}
          </p>
        ) : null}
        {done ? (
          <p className="text-sm font-medium">
            Added {done.created}. Skipped {done.duplicates} duplicates, {done.invalid} invalid rows
            and {done.suppressed} on your Do Not Contact list.
          </p>
        ) : null}
        {preview && !done ? (
          <div className="grid gap-2">
            <p className="text-sm">
              Columns used:{" "}
              {Object.entries(preview.columns)
                .map(([from, to]) => `${from} → ${to}`)
                .join(", ") || "none"}
            </p>
            <ul className="max-h-80 divide-y overflow-y-auto rounded-lg border text-sm">
              {preview.rows.map((r) => (
                <li
                  key={r.row}
                  className="flex flex-wrap items-center justify-between gap-2 px-3 py-2"
                >
                  <span>
                    <span className="text-muted-foreground">Row {r.row}: </span>
                    {r.full_name ?? "—"} {r.email ? `<${r.email}>` : ""}{" "}
                    {r.company_name ? `· ${r.company_name}` : ""}
                    {r.message ? (
                      <span className="block text-xs text-muted-foreground">{r.message}</span>
                    ) : null}
                  </span>
                  <Badge variant={OUTCOME[r.outcome].variant}>{OUTCOME[r.outcome].label}</Badge>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

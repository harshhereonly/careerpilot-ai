"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { useMutation } from "@tanstack/react-query";
import { DownloadIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";
import { z } from "zod";

import { useAuth } from "@/components/auth/auth-provider";
import { TextField } from "@/components/forms/fields";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, apiSend, errorMessage } from "@/lib/api/client";

export const DELETE_PHRASE = "DELETE MY ACCOUNT";

export function DataCard({ email }: { email: string | null }) {
  const signedIn = useSignedIn();
  const { signOut } = useAuth();
  const [phrase, setPhrase] = useState("");
  const [typedEmail, setTypedEmail] = useState("");
  const exportData = useMutation({
    mutationFn: () => apiFetch("/api/v1/account/export", z.record(z.string(), z.unknown())),
    onSuccess: (data) => {
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download = `careerpilot-export-${new Date().toISOString().slice(0, 10)}.json`;
      link.click();
      URL.revokeObjectURL(url);
    },
  });
  const remove = useMutation({
    mutationFn: () =>
      apiSend(
        "/api/v1/account/delete",
        z.object({ deleted: z.boolean(), files_deleted: z.number(), sign_in_deleted: z.boolean() }),
        "POST",
        { confirm: phrase, email: typedEmail.trim() },
      ),
    onSuccess: () => void signOut(),
  });
  const ready =
    phrase === DELETE_PHRASE &&
    Boolean(email) &&
    typedEmail.trim().toLowerCase() === email?.toLowerCase();
  return (
    <Card>
      <CardHeader>
        <CardTitle>Your data</CardTitle>
        <CardDescription>
          Download everything CareerPilot stores about you, or delete your account.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-5 text-sm">
        <div className="grid gap-2">
          <p className="text-muted-foreground">
            The export is a JSON file with your profile, resumes, opportunities, applications,
            contacts, drafts, emails, follow-ups and usage. Stored Gmail tokens are never included.
          </p>
          <Button
            variant="outline"
            className="w-fit"
            disabled={!signedIn || exportData.isPending}
            onClick={() => exportData.mutate()}
          >
            <DownloadIcon /> {exportData.isPending ? "Preparing…" : "Export my data"}
          </Button>
          {exportData.error ? (
            <p role="alert" className="text-destructive">
              {errorMessage(exportData.error)}
            </p>
          ) : null}
        </div>
        <div className="grid gap-3 rounded-lg border border-destructive/50 p-3">
          <p>
            <strong>Delete account.</strong> This permanently deletes your files, every record and
            your Gmail connection. It cannot be undone. Export your data first if you want a copy.
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            <TextField label={`Type ${DELETE_PHRASE}`} value={phrase} onChange={setPhrase} />
            <TextField label="Your sign-in email" value={typedEmail} onChange={setTypedEmail} />
          </div>
          <Button
            variant="destructive"
            className="w-fit"
            disabled={!ready || remove.isPending}
            onClick={() => remove.mutate()}
          >
            <Trash2Icon /> {remove.isPending ? "Deleting…" : "Delete my account"}
          </Button>
          {remove.error ? (
            <p role="alert" className="text-destructive">
              {errorMessage(remove.error)}
            </p>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}

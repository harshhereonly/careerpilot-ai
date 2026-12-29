"use client";

import { useState } from "react";

import { EmptyState, ErrorState, LoadingRows } from "@/components/common/states";
import { SelectField, TextField } from "@/components/forms/fields";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { errorMessage } from "@/lib/api/client";
import { useContactMutations, useSuppression } from "@/lib/api/contacts";
import { BanIcon } from "lucide-react";

const REASONS = [
  { value: "manual", label: "My decision" },
  { value: "opt_out", label: "Asked not to be contacted" },
  { value: "bounce", label: "Bounced" },
  { value: "complaint", label: "Complaint" },
];

export function SuppressionPanel() {
  const list = useSuppression();
  const { suppress, unsuppress } = useContactMutations();
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("manual");
  const add = () => {
    const v = value.trim().toLowerCase();
    suppress.mutate(v.includes("@") ? { email: v, reason } : { domain: v, reason }, {
      onSuccess: () => setValue(""),
    });
  };
  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">
        Addresses and whole domains here are never emailed. Contacts who match are marked Do Not
        Contact automatically.
      </p>
      <div className="grid gap-3 sm:grid-cols-[1fr_14rem_auto] sm:items-end">
        <TextField
          label="Email or domain"
          value={value}
          onChange={setValue}
          placeholder="name@company.com or company.com"
        />
        <SelectField
          label="Reason"
          value={reason}
          options={REASONS}
          onChange={(v) => setReason(v || "manual")}
        />
        <Button disabled={!value.trim() || suppress.isPending} onClick={add}>
          Add
        </Button>
      </div>
      {(suppress.error ?? unsuppress.error) ? (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(suppress.error ?? unsuppress.error)}
        </p>
      ) : null}
      {list.isPending ? <LoadingRows rows={2} /> : null}
      {list.isError ? <ErrorState error={list.error} /> : null}
      {list.data?.length === 0 ? (
        <EmptyState icon={BanIcon} title="The list is empty">
          Add anyone who asked you not to contact them.
        </EmptyState>
      ) : null}
      <ul className="divide-y rounded-lg border">
        {(list.data ?? []).map((e) => (
          <li
            key={e.id}
            className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm"
          >
            <span>
              {e.email ?? `@${e.domain}`}{" "}
              <Badge variant="outline">
                {REASONS.find((r) => r.value === e.reason)?.label ?? e.reason}
              </Badge>
            </span>
            {e.reason === "opt_out" || e.reason === "complaint" ? (
              <span className="text-xs text-muted-foreground">Permanent</span>
            ) : (
              <Button size="sm" variant="ghost" onClick={() => unsuppress.mutate(e.id)}>
                Remove
              </Button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

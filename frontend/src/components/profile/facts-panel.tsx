"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { CheckIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";

import { SelectField, TextField } from "@/components/forms/fields";
import { ErrorState, LoadingRows } from "@/components/common/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { errorMessage } from "@/lib/api/client";
import { useFactMutations, useFacts } from "@/lib/api/resumes";

const CATEGORIES = [
  { value: "education", label: "Education" },
  { value: "experience", label: "Experience" },
  { value: "project", label: "Project" },
  { value: "skill", label: "Skill" },
  { value: "award", label: "Award" },
  { value: "certification", label: "Certification" },
  { value: "activity", label: "Activity" },
  { value: "other", label: "Other" },
];

/** Facts are the only claims AI drafts may make about you. Suggested ones wait for your confirmation. */
export function FactsPanel() {
  const signedIn = useSignedIn();
  const facts = useFacts();
  const { add, edit, remove } = useFactMutations();
  const [category, setCategory] = useState("project");
  const [text, setText] = useState("");
  const error = add.error ?? edit.error ?? remove.error;

  if (signedIn && facts.isPending) return <LoadingRows />;
  if (facts.isError) return <ErrorState error={facts.error} />;
  const list = facts.data ?? [];
  const pending = list.filter((f) => !f.verified).length;

  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">
        AI-written emails and cover letters may only mention facts you have confirmed here. Facts
        suggested from a resume start unconfirmed{pending ? ` (${pending} waiting)` : ""}.
      </p>
      <div className="grid gap-3 sm:grid-cols-[12rem_1fr_auto] sm:items-end">
        <SelectField
          label="Category"
          value={category}
          onChange={(v) => setCategory(v || "other")}
          options={CATEGORIES}
        />
        <TextField
          label="Fact"
          value={text}
          onChange={setText}
          placeholder="Built a React app used by 300 students"
        />
        <Button
          disabled={!signedIn || text.trim().length < 3 || add.isPending}
          onClick={() =>
            add.mutate({ category, fact: text.trim() }, { onSuccess: () => setText("") })
          }
        >
          Add fact
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(error)}
        </p>
      ) : null}
      {list.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No facts yet. Add one above, or suggest some from a resume.
        </p>
      ) : (
        <ul className="grid gap-2">
          {list.map((fact) => (
            <li
              key={fact.id}
              className="flex flex-wrap items-start justify-between gap-2 rounded-lg border p-3"
            >
              <div className="grid min-w-0 flex-1 gap-1">
                <span className="text-sm break-words">{fact.fact}</span>
                <span className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                  <Badge variant="outline">{fact.category}</Badge>
                  {fact.verified ? (
                    <Badge>Confirmed</Badge>
                  ) : (
                    <Badge variant="secondary">Needs your confirmation</Badge>
                  )}
                  {fact.source ? <span>from {fact.source}</span> : null}
                </span>
              </div>
              <div className="flex gap-1">
                {!fact.verified ? (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => edit.mutate({ id: fact.id, verified: true })}
                  >
                    <CheckIcon /> Confirm
                  </Button>
                ) : (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => edit.mutate({ id: fact.id, verified: false })}
                  >
                    Unconfirm
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label="Delete fact"
                  onClick={() => remove.mutate(fact.id)}
                >
                  <Trash2Icon />
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

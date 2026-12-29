"use client";

import { DownloadIcon, SparklesIcon } from "lucide-react";
import { useRef, useState } from "react";

import { ErrorState, LoadingRows, SaveStatus } from "@/components/common/states";
import { TagInput } from "@/components/forms/tag-input";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { errorMessage } from "@/lib/api/client";
import {
  ACCEPTED_TYPES,
  checkFile,
  formatBytes,
  openDownload,
  useAnalyzeResume,
  useImportSkills,
  useReplaceResume,
  useResume,
  useSuggestFacts,
  useUpdateResume,
  type ResumeDetail,
} from "@/lib/api/resumes";

export function ResumeDetailPanel({ id }: { id: string }) {
  const query = useResume(id);
  if (query.isPending) return <LoadingRows rows={3} />;
  if (query.isError) return <ErrorState error={query.error} />;
  return <Detail key={`${query.data.id}-${query.data.version}`} resume={query.data} />;
}

function List({ title, items }: { title: string; items?: string[] | null }) {
  if (!items || items.length === 0) return null;
  return (
    <div className="grid gap-1">
      <p className="text-sm font-medium">{title}</p>
      <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

function Detail({ resume }: { resume: ResumeDetail }) {
  const [name, setName] = useState(resume.name);
  const [tags, setTags] = useState(resume.tags);
  const [message, setMessage] = useState<string | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const update = useUpdateResume();
  const analyze = useAnalyzeResume();
  const replace = useReplaceResume();
  const suggest = useSuggestFacts();
  const importSkills = useImportSkills();
  const analysis = resume.analysis;
  const ai = analysis.ai;

  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader>
          <CardTitle>Details</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4">
          <div className="grid gap-1.5">
            <Label htmlFor="resume-name">Name</Label>
            <Input
              id="resume-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={120}
            />
          </div>
          <TagInput
            label="Tags"
            value={tags}
            onChange={setTags}
            max={10}
            placeholder="backend, data, 2026…"
          />
          <div className="flex flex-wrap items-center gap-2">
            <Button
              disabled={update.isPending || !name.trim()}
              onClick={() => update.mutate({ id: resume.id, name: name.trim(), tags })}
            >
              Save
            </Button>
            <SaveStatus pending={update.isPending} error={update.error} saved={update.isSuccess} />
          </div>
          <div className="grid gap-2 text-sm">
            <p className="font-medium">Versions</p>
            <ul className="grid gap-1">
              {resume.versions.map((v) => (
                <li
                  key={v.version}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-md border px-3 py-2"
                >
                  <span>
                    v{v.version} · {v.original_filename} · {formatBytes(v.size_bytes)} ·{" "}
                    {new Date(v.created_at).toLocaleDateString()}
                  </span>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      void openDownload(resume.id, v.version).catch((e) =>
                        setMessage(errorMessage(e)),
                      )
                    }
                  >
                    <DownloadIcon /> Download
                  </Button>
                </li>
              ))}
            </ul>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="outline"
                disabled={replace.isPending}
                onClick={() => fileInput.current?.click()}
              >
                Upload a new version
              </Button>
              <span className="text-xs text-muted-foreground">
                Earlier versions are kept unchanged.
              </span>
            </div>
            <input
              ref={fileInput}
              type="file"
              accept={ACCEPTED_TYPES}
              className="hidden"
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (!file) return;
                const issue = checkFile(file);
                if (issue) return setMessage(issue);
                setProgress(0);
                replace.mutate(
                  { id: resume.id, file, onProgress: setProgress },
                  {
                    onError: (e) => setMessage(errorMessage(e)),
                    onSettled: () => setProgress(null),
                  },
                );
              }}
            />
            {progress !== null ? (
              <Progress value={Math.round(progress * 100)} aria-label="Upload progress" />
            ) : null}
          </div>
          {message ? (
            <p role="alert" className="text-sm text-destructive">
              {message}
            </p>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>What was read from it</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4">
          {resume.parse_status === "failed" ? (
            <p className="text-sm text-destructive">{resume.parse_error}</p>
          ) : (
            <>
              <div className="flex flex-wrap gap-1.5">
                {resume.skills.length === 0 ? (
                  <span className="text-sm text-muted-foreground">
                    No known skills were found in the text.
                  </span>
                ) : (
                  resume.skills.map((skill) => (
                    <Badge key={skill} variant="secondary">
                      {skill}
                    </Badge>
                  ))
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="outline"
                  disabled={importSkills.isPending || resume.skills.length === 0}
                  onClick={() =>
                    importSkills.mutate(resume.id, {
                      onSuccess: () => setMessage(null),
                      onError: (e) => setMessage(errorMessage(e)),
                    })
                  }
                >
                  Add these skills to my profile
                </Button>
                <Button
                  variant="outline"
                  disabled={suggest.isPending}
                  onClick={() =>
                    suggest.mutate(resume.id, { onError: (e) => setMessage(errorMessage(e)) })
                  }
                >
                  Suggest facts to confirm
                </Button>
              </div>
              {importSkills.isSuccess ? (
                <p className="text-sm text-muted-foreground">Skills added to your profile.</p>
              ) : null}
              {suggest.data ? (
                <p className="text-sm text-muted-foreground">
                  {suggest.data.created === 0
                    ? "No new facts found."
                    : `${suggest.data.created} facts added for you to confirm on your Career profile (Facts tab). Nothing is used until you confirm it.`}
                </p>
              ) : null}
              <details className="text-sm">
                <summary className="cursor-pointer text-muted-foreground">
                  Show the extracted text
                </summary>
                <pre className="mt-2 max-h-80 overflow-auto rounded-md bg-muted p-3 text-xs whitespace-pre-wrap">
                  {resume.parsed_text}
                </pre>
              </details>
            </>
          )}
        </CardContent>
      </Card>

      {resume.parse_status === "parsed" ? (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between gap-2">
            <CardTitle>Review</CardTitle>
            <Button
              size="sm"
              variant="outline"
              disabled={analyze.isPending}
              onClick={() => analyze.mutate(resume.id)}
            >
              <SparklesIcon /> {analyze.isPending ? "Analyzing…" : "Analyze again"}
            </Button>
          </CardHeader>
          <CardContent className="grid gap-4">
            {typeof analysis.completeness === "number" ? (
              <div className="grid gap-1">
                <p className="text-sm">
                  Completeness: <span className="font-medium">{analysis.completeness}%</span>
                </p>
                <p className="text-xs text-muted-foreground">{analysis.note}</p>
              </div>
            ) : null}
            <List title="Strengths" items={analysis.strengths} />
            <List title="Suggestions" items={analysis.suggestions} />
            {analysis.ai_status === "not_configured" ? (
              <p className="text-sm text-muted-foreground">
                AI review is not configured on the server yet (GEMINI_API_KEY).
              </p>
            ) : null}
            {analysis.ai_status === "failed" ? (
              <p className="text-sm text-destructive">AI review failed: {analysis.ai_error}</p>
            ) : null}
            {ai ? (
              <div className="grid gap-3 rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">
                  AI review ({analysis.ai_provider}). Check it against your resume.
                </p>
                {ai.summary ? <p className="text-sm">{ai.summary}</p> : null}
                <List title="Strengths" items={ai.strengths} />
                <List title="Improvements" items={ai.improvements} />
                <List title="Roles this resume supports" items={ai.suitable_roles} />
                <List
                  title="Keywords to consider (only if true for you)"
                  items={ai.keywords_to_consider}
                />
              </div>
            ) : null}
            {analyze.error ? (
              <p className="text-sm text-destructive">{errorMessage(analyze.error)}</p>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

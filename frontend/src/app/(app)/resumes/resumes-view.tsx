"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { DownloadIcon, FileTextIcon, StarIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";

import { ConfirmButton } from "@/components/common/confirm";
import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
  PreviewNotice,
} from "@/components/common/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { errorMessage } from "@/lib/api/client";
import {
  formatBytes,
  openDownload,
  useDeleteResume,
  useMakePrimary,
  useResumes,
  type Resume,
} from "@/lib/api/resumes";
import { cn } from "@/lib/utils";

import { ResumeDetailPanel } from "./resume-detail";
import { UploadZone } from "./upload-zone";

export function ResumesView() {
  const signedIn = useSignedIn();
  const resumes = useResumes();
  const [selected, setSelected] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const primary = useMakePrimary();
  const remove = useDeleteResume();
  const list = resumes.data ?? [];
  const current = selected ?? list[0]?.id ?? null;

  return (
    <div className="grid gap-6">
      <PageHeader
        title="Resumes"
        description="Upload PDF or Word resumes. CareerPilot reads them, keeps every version, and never edits your original files."
      />
      <PreviewNotice />
      <UploadZone onUploaded={setSelected} />
      {problem ? (
        <p role="alert" className="text-sm text-destructive">
          {problem}
        </p>
      ) : null}
      {signedIn && resumes.isPending ? <LoadingRows /> : null}
      {resumes.isError ? <ErrorState error={resumes.error} /> : null}
      {list.length === 0 && !resumes.isPending ? (
        <EmptyState icon={FileTextIcon} title="No resumes yet">
          Upload your first resume above. It becomes your primary resume, used for matching and
          drafts.
        </EmptyState>
      ) : null}
      {list.length > 0 ? (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)]">
          <ul className="grid content-start gap-2">
            {list.map((resume) => (
              <li key={resume.id}>
                <ResumeCard
                  resume={resume}
                  active={resume.id === current}
                  onSelect={() => setSelected(resume.id)}
                  onPrimary={() =>
                    primary.mutate(resume.id, { onError: (e) => setProblem(errorMessage(e)) })
                  }
                  onDownload={() =>
                    void openDownload(resume.id).catch((e) => setProblem(errorMessage(e)))
                  }
                  onDelete={() =>
                    remove.mutateAsync(resume.id).then(
                      () => setSelected(null),
                      (e) => setProblem(errorMessage(e)),
                    )
                  }
                />
              </li>
            ))}
          </ul>
          {current ? <ResumeDetailPanel id={current} /> : null}
        </div>
      ) : null}
    </div>
  );
}

function ResumeCard({
  resume,
  active,
  onSelect,
  onPrimary,
  onDownload,
  onDelete,
}: {
  resume: Resume;
  active: boolean;
  onSelect: () => void;
  onPrimary: () => void;
  onDownload: () => void;
  onDelete: () => Promise<unknown>;
}) {
  return (
    <Card className={cn("transition-colors", active && "ring-2 ring-primary")}>
      <CardContent className="grid gap-3 pt-4">
        <button type="button" onClick={onSelect} className="grid gap-1 text-left">
          <span className="flex flex-wrap items-center gap-2 font-medium">
            {resume.name}
            {resume.is_default ? <Badge>Primary</Badge> : null}
            {resume.parse_status === "failed" ? (
              <Badge variant="destructive">Not readable</Badge>
            ) : null}
          </span>
          <span className="text-xs text-muted-foreground">
            v{resume.version} · {resume.original_filename} · {formatBytes(resume.size_bytes)}
            {resume.completeness !== null ? ` · ${resume.completeness}% complete` : ""}
          </span>
          {resume.tags.length > 0 ? (
            <span className="flex flex-wrap gap-1">
              {resume.tags.map((tag) => (
                <Badge key={tag} variant="outline">
                  {tag}
                </Badge>
              ))}
            </span>
          ) : null}
        </button>
        <div className="flex flex-wrap gap-1">
          {!resume.is_default ? (
            <Button size="sm" variant="ghost" onClick={onPrimary}>
              <StarIcon /> Make primary
            </Button>
          ) : null}
          <Button size="sm" variant="ghost" onClick={onDownload}>
            <DownloadIcon /> Download
          </Button>
          <ConfirmButton
            trigger={
              <Button size="sm" variant="ghost" className="text-destructive">
                <Trash2Icon /> Delete
              </Button>
            }
            title={`Delete "${resume.name}"?`}
            description="This deletes every version of this resume and its files. Facts you confirmed stay in your profile. This cannot be undone."
            confirmLabel="Delete"
            onConfirm={onDelete}
          />
        </div>
      </CardContent>
    </Card>
  );
}

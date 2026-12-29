"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { UploadIcon } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";

import { Progress } from "@/components/ui/progress";
import { errorMessage } from "@/lib/api/client";
import { ACCEPTED_TYPES, checkFile, useUploadResume } from "@/lib/api/resumes";
import { cn } from "@/lib/utils";

export function UploadZone({ onUploaded }: { onUploaded: (id: string) => void }) {
  const signedIn = useSignedIn();
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const upload = useUploadResume();
  const disabled = !signedIn || upload.isPending;

  function start(file: File | undefined) {
    if (!file || disabled) return;
    const issue = checkFile(file);
    setProblem(issue);
    if (issue) return;
    setProgress(0);
    upload.mutate(
      { file, onProgress: setProgress },
      {
        onSuccess: (resume) => onUploaded(resume.id),
        onError: (error) => setProblem(errorMessage(error)),
        onSettled: () => setProgress(null),
      },
    );
  }

  function onDrop(event: DragEvent<HTMLButtonElement>) {
    event.preventDefault();
    setDragging(false);
    start(event.dataTransfer.files[0]);
  }

  return (
    <div className="grid gap-2">
      <button
        type="button"
        disabled={disabled}
        onClick={() => input.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={cn(
          "flex flex-col items-center gap-2 rounded-xl border-2 border-dashed p-8 text-center transition-colors disabled:cursor-not-allowed disabled:opacity-60",
          dragging ? "border-primary bg-primary/5" : "hover:bg-muted/50",
        )}
      >
        <UploadIcon className="size-6 text-muted-foreground" />
        <span className="font-medium">Drop a resume here, or click to choose a file</span>
        <span className="text-sm text-muted-foreground">
          PDF or Word (.docx), up to 5 MB. Stored privately.
        </span>
      </button>
      <input
        ref={input}
        type="file"
        accept={ACCEPTED_TYPES}
        className="hidden"
        onChange={(event) => {
          start(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
      {progress !== null ? (
        <div className="grid gap-1">
          <Progress value={Math.round(progress * 100)} aria-label="Upload progress" />
          <span className="text-xs text-muted-foreground">
            {progress < 1 ? `Uploading… ${Math.round(progress * 100)}%` : "Reading the file…"}
          </span>
        </div>
      ) : null}
      {problem ? (
        <p role="alert" className="text-sm text-destructive">
          {problem}
        </p>
      ) : null}
    </div>
  );
}

"use client";

import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api/client";
import { useAuth } from "@/components/auth/auth-provider";
import { SignInLink } from "@/components/auth/sign-in-link";

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="grid gap-1">
        <h2 className="text-2xl font-semibold tracking-tight">{title}</h2>
        {description ? <p className="text-sm text-muted-foreground">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
    </div>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  children,
  action,
}: {
  icon: LucideIcon;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <Card>
      <CardContent className="flex flex-col items-center gap-3 py-14 text-center">
        <span className="flex size-12 items-center justify-center rounded-full bg-muted">
          <Icon className="size-5 text-muted-foreground" />
        </span>
        <p className="font-medium">{title}</p>
        {children ? <div className="max-w-md text-sm text-muted-foreground">{children}</div> : null}
        {action}
      </CardContent>
    </Card>
  );
}

export function ErrorState({
  error,
  title = "Could not load this",
}: {
  error: unknown;
  title?: string;
}) {
  return (
    <Alert variant="destructive">
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>{errorMessage(error)}</AlertDescription>
    </Alert>
  );
}

export function LoadingRows({ rows = 3 }: { rows?: number }) {
  return (
    <div className="grid gap-3" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} className="h-16 w-full" />
      ))}
    </div>
  );
}

/**
 * Shown on data pages when nothing can load: either sign-in is paused (preview mode) or the
 * visitor has not signed in. Signing in is optional, so pages stay open either way.
 */
export function PreviewNotice() {
  const { state } = useAuth();
  if (state.status === "signed-in" || state.status === "loading") return null;
  if (state.status === "signed-out") {
    return (
      <Alert>
        <AlertTitle>You are not signed in</AlertTitle>
        <AlertDescription>
          You can look around freely. <SignInLink className="font-medium underline" /> to load and
          save your own data.
        </AlertDescription>
      </Alert>
    );
  }
  return (
    <Alert>
      <AlertTitle>Preview mode</AlertTitle>
      <AlertDescription>
        Sign-in is paused, so this page shows no data and saving is turned off. Turn sign-in on
        (NEXT_PUBLIC_AUTH_ENABLED=true) to use it.
      </AlertDescription>
    </Alert>
  );
}

export function SaveStatus({
  pending,
  error,
  saved,
}: {
  pending: boolean;
  error: unknown;
  saved: boolean;
}) {
  if (pending) return <span className="text-sm text-muted-foreground">Saving…</span>;
  if (error)
    return (
      <span role="alert" className="text-sm text-destructive">
        {errorMessage(error)}
      </span>
    );
  if (saved) return <span className="text-sm text-muted-foreground">Saved</span>;
  return null;
}

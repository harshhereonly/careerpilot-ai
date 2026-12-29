"use client";

import { BookmarkIcon, ExternalLinkIcon, EyeOffIcon, StarIcon } from "lucide-react";
import Link from "next/link";

import { ErrorState, LoadingRows } from "@/components/common/states";
import { MatchBadge } from "@/components/opportunities/match-badge";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { useApplicationMutations } from "@/lib/api/applications";
import { errorMessage } from "@/lib/api/client";
import {
  TYPE_LABELS,
  formatPay,
  timeAgo,
  useListing,
  useSetListingState,
} from "@/lib/api/opportunities";
import { useResumes } from "@/lib/api/resumes";

const PART_LABELS: Record<string, string> = {
  skills: "Skills",
  role: "Role",
  experience: "Experience and projects",
  education: "Education and eligibility",
  location: "Location and work mode",
  other: "Other preferences",
};

export function ListingSheet({ id, onClose }: { id: string | null; onClose: () => void }) {
  return (
    <Sheet open={Boolean(id)} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full overflow-y-auto data-[side=right]:sm:max-w-2xl">
        {id ? <Body id={id} /> : null}
      </SheetContent>
    </Sheet>
  );
}

function Body({ id }: { id: string }) {
  const listing = useListing(id);
  const setState = useSetListingState();
  const { create } = useApplicationMutations();
  const resumes = useResumes();
  if (listing.isPending) return <LoadingRows rows={5} />;
  if (listing.isError) return <ErrorState error={listing.error} />;
  const l = listing.data;
  const analysis = l.analysis;
  const pay = formatPay(l);
  const recommended = resumes.data?.find((r) => r.id === analysis?.recommended_resume_id);
  const status = l.match?.status;
  const error = setState.error ?? create.error;

  return (
    <div className="grid gap-5 p-4">
      <SheetHeader className="p-0">
        <SheetTitle className="text-lg">{l.title}</SheetTitle>
        <SheetDescription>
          {l.company_name}
          {l.location ? ` · ${l.location}` : ""}
          {l.work_mode ? ` · ${l.work_mode}` : ""}
        </SheetDescription>
      </SheetHeader>
      <div className="flex flex-wrap gap-1.5">
        <MatchBadge score={analysis?.score ?? l.match?.score} />
        <Badge variant="outline">{TYPE_LABELS[l.employment_type] ?? l.employment_type}</Badge>
        {l.experience_level ? <Badge variant="outline">{l.experience_level}</Badge> : null}
        {l.duration_months ? <Badge variant="outline">{l.duration_months} months</Badge> : null}
        {pay ? <Badge variant="outline">{pay}</Badge> : null}
      </div>
      <div className="flex flex-wrap gap-2">
        <a
          href={l.apply_url}
          target="_blank"
          rel="noopener noreferrer"
          className={buttonVariants()}
        >
          Apply on {l.source} <ExternalLinkIcon />
        </a>
        <Button
          variant="outline"
          disabled={setState.isPending}
          onClick={() =>
            setState.mutate({ id: l.id, status: status === "saved" ? "new" : "saved" })
          }
        >
          <BookmarkIcon /> {status === "saved" ? "Unsave" : "Save"}
        </Button>
        <Button
          variant="outline"
          disabled={setState.isPending}
          onClick={() => setState.mutate({ id: l.id, status: "interested" })}
        >
          <StarIcon /> Interested
        </Button>
        <Button
          variant="ghost"
          disabled={setState.isPending}
          onClick={() =>
            setState.mutate({ id: l.id, status: status === "dismissed" ? "new" : "dismissed" })
          }
        >
          <EyeOffIcon /> {status === "dismissed" ? "Undo dismiss" : "Not for me"}
        </Button>
        {l.match?.has_application ? (
          <Link href="/applications" className={buttonVariants({ variant: "secondary" })}>
            View application
          </Link>
        ) : (
          <Button
            variant="secondary"
            disabled={create.isPending}
            onClick={() => create.mutate({ listing_id: l.id })}
          >
            Track application
          </Button>
        )}
      </div>
      {create.isSuccess ? (
        <p className="text-sm text-muted-foreground">Added to Applications.</p>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(error)}
        </p>
      ) : null}
      <p className="text-xs text-muted-foreground">
        {l.attribution ?? `Source: ${l.source}`}
        {l.posted_at ? ` · posted ${timeAgo(l.posted_at)}` : ""}
        {l.deadline ? ` · apply by ${new Date(l.deadline).toLocaleDateString()}` : ""}
        {l.source_url ? (
          <>
            {" · "}
            <a href={l.source_url} target="_blank" rel="noopener noreferrer" className="underline">
              original listing
            </a>
          </>
        ) : null}
      </p>

      {analysis ? (
        <section className="grid gap-3 rounded-lg border p-3">
          <h3 className="font-medium">Why this score</h3>
          <ul className="grid gap-2">
            {Object.entries(analysis.breakdown).map(([name, part]) => (
              <li key={name} className="grid gap-0.5 text-sm">
                <span className="flex justify-between gap-2">
                  <span>{PART_LABELS[name] ?? name}</span>
                  <span className="text-muted-foreground tabular-nums">
                    {part.points ?? 0} / {part.weight ?? 0}
                  </span>
                </span>
                {[...part.reasons, ...part.gaps].map((reason) => (
                  <span key={reason} className="text-xs text-muted-foreground">
                    {reason}
                  </span>
                ))}
              </li>
            ))}
          </ul>
          {recommended ? (
            <p className="text-sm">
              Recommended resume: <span className="font-medium">{recommended.name}</span>
            </p>
          ) : null}
          <p className="text-xs text-muted-foreground">{analysis.disclaimer}</p>
        </section>
      ) : null}

      {l.skills.length ? (
        <div className="flex flex-wrap gap-1">
          {l.skills.map((s) => (
            <Badge key={s} variant="secondary">
              {s}
            </Badge>
          ))}
        </div>
      ) : null}
      {l.description ? (
        <div className="text-sm leading-relaxed whitespace-pre-line">{l.description}</div>
      ) : null}
    </div>
  );
}

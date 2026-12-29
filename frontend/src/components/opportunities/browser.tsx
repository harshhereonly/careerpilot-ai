"use client";

import { useSignedIn } from "@/components/auth/auth-provider";
import { publicConfig } from "@/lib/config";

import { BookmarkIcon, EyeOffIcon, RefreshCwIcon, SearchIcon } from "lucide-react";
import { useState } from "react";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
  PreviewNotice,
} from "@/components/common/states";
import { SelectField } from "@/components/forms/fields";
import { ListingSheet } from "@/components/opportunities/listing-sheet";
import { MatchBadge } from "@/components/opportunities/match-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/lib/api/client";
import {
  TYPE_LABELS,
  formatPay,
  timeAgo,
  useDiscoveryStatus,
  useListings,
  useRematch,
  useSetListingState,
  type Filters,
} from "@/lib/api/opportunities";
import { navItem } from "@/lib/navigation";

const WORK = [
  { value: "remote", label: "Remote" },
  { value: "hybrid", label: "Hybrid" },
  { value: "onsite", label: "On-site" },
];
const LEVELS = [
  { value: "fresher", label: "Fresher" },
  { value: "entry", label: "Entry level" },
  { value: "mid", label: "Mid level" },
  { value: "senior", label: "Senior" },
];
const POSTED = [
  { value: "1", label: "Last 24 hours" },
  { value: "7", label: "Last 7 days" },
  { value: "30", label: "Last 30 days" },
];
const SCORES = [
  { value: "70", label: "70% or more" },
  { value: "50", label: "50% or more" },
  { value: "35", label: "35% or more" },
];
const SORTS = [
  { value: "match", label: "Best match" },
  { value: "newest", label: "Newest" },
  { value: "deadline", label: "Deadline soonest" },
  { value: "company", label: "Company A–Z" },
];
const JOB_TYPES = [
  { value: "full_time", label: "Full-time" },
  { value: "part_time", label: "Part-time" },
  { value: "contract", label: "Contract" },
  { value: "other", label: "Type not stated" },
];
const STATES = [
  { value: "saved", label: "Saved" },
  { value: "interested", label: "Interested" },
  { value: "dismissed", label: "Dismissed" },
];

export function OpportunityBrowser({ kind }: { kind: "internship" | "job" }) {
  const signedIn = useSignedIn();
  const item = navItem(kind === "internship" ? "/internships" : "/jobs");
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState<Filters>({ kind, sort: "match", page: 1 });
  const [open, setOpen] = useState<string | null>(null);
  const listings = useListings(filters);
  const status = useDiscoveryStatus();
  const rematch = useRematch();
  const setState = useSetListingState();
  const set = (patch: Partial<Filters>) =>
    setFilters((f) => ({ ...f, ...patch, page: patch.page ?? 1 }));
  const data = listings.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const lastRun = status.data?.sources
    .map((s) => s.last_finished_at)
    .filter((d): d is string => Boolean(d))
    .sort()
    .at(-1);

  return (
    <div className="grid gap-5">
      <PageHeader
        title={item.title}
        description={item.description}
        actions={
          <Button
            variant="outline"
            size="sm"
            disabled={!signedIn || rematch.isPending}
            onClick={() => rematch.mutate()}
          >
            <RefreshCwIcon /> {rematch.isPending ? "Matching…" : "Re-match with my profile"}
          </Button>
        }
      />
      <PreviewNotice />
      <p className="text-xs text-muted-foreground">
        {lastRun ? `Listings refreshed ${timeAgo(lastRun)}. ` : ""}
        Collected from official job board APIs. Apply links go to the original source.
        {rematch.data
          ? ` Re-matched: ${rematch.data.created} new, ${rematch.data.updated} updated.`
          : ""}
      </p>

      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          set({ q: search.trim() || undefined });
        }}
      >
        <Input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search title, company or description"
          aria-label="Search"
        />
        <Button type="submit" variant="secondary">
          <SearchIcon /> Search
        </Button>
      </form>
      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <SelectField
          label="Work mode"
          value={filters.work_mode ?? ""}
          options={WORK}
          placeholder="Any"
          onChange={(v) => set({ work_mode: v || undefined })}
        />
        <div className="grid gap-1.5">
          <label htmlFor={`${kind}-location`} className="text-sm font-medium">
            Location
          </label>
          <Input
            id={`${kind}-location`}
            placeholder="City or country"
            onBlur={(e) => set({ location: e.target.value.trim() || undefined })}
          />
        </div>
        {kind === "job" ? (
          <SelectField
            label="Type"
            value={filters.employment_type ?? ""}
            options={JOB_TYPES}
            placeholder="All job types"
            onChange={(v) => set({ employment_type: v || undefined })}
          />
        ) : (
          <SelectField
            label="Experience"
            value={filters.experience ?? ""}
            options={LEVELS}
            placeholder="Any"
            onChange={(v) => set({ experience: v || undefined })}
          />
        )}
        <SelectField
          label="Posted"
          value={filters.posted_within_days?.toString() ?? ""}
          options={POSTED}
          placeholder="Any time"
          onChange={(v) => set({ posted_within_days: v ? Number(v) : undefined })}
        />
        <SelectField
          label="Match"
          value={filters.min_score?.toString() ?? ""}
          options={SCORES}
          placeholder="Any"
          onChange={(v) => set({ min_score: v ? Number(v) : undefined })}
        />
        <SelectField
          label="Sort"
          value={filters.sort}
          options={SORTS}
          placeholder="Best match"
          onChange={(v) => set({ sort: (v || "match") as Filters["sort"] })}
        />
        <SelectField
          label="Your status"
          value={filters.state ?? ""}
          options={STATES}
          placeholder="All but dismissed"
          onChange={(v) => set({ state: v || undefined })}
        />
      </div>

      {signedIn && listings.isPending ? <LoadingRows rows={5} /> : null}
      {listings.isError ? <ErrorState error={listings.error} /> : null}
      {setState.error ? (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(setState.error)}
        </p>
      ) : null}
      {data && data.items.length === 0 ? (
        <EmptyState icon={item.icon} title="Nothing matches these filters">
          Try fewer filters. New listings arrive with each discovery run.
        </EmptyState>
      ) : null}
      {!signedIn ? (
        <EmptyState icon={item.icon} title="Sign in to see listings">
          {publicConfig.authEnabled
            ? "Listings and your match scores load once you sign in."
            : "Listings and your match scores load once sign-in is turned on."}
        </EmptyState>
      ) : null}

      {data && data.items.length > 0 ? (
        <>
          <p className="text-sm text-muted-foreground">{data.total.toLocaleString()} listings</p>
          <ul className="grid gap-3">
            {data.items.map((l) => {
              const pay = formatPay(l);
              return (
                <li key={l.id}>
                  <Card>
                    <CardContent className="grid gap-2 pt-4">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <button
                          type="button"
                          className="grid min-w-0 gap-0.5 text-left"
                          onClick={() => setOpen(l.id)}
                        >
                          <span className="font-medium break-words hover:underline">{l.title}</span>
                          <span className="text-sm text-muted-foreground">
                            {l.company_name}
                            {l.location ? ` · ${l.location}` : ""}
                          </span>
                        </button>
                        <MatchBadge score={l.match?.score} />
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        <Badge variant="outline">
                          {TYPE_LABELS[l.employment_type] ?? l.employment_type}
                        </Badge>
                        {l.work_mode ? <Badge variant="outline">{l.work_mode}</Badge> : null}
                        {l.duration_months ? (
                          <Badge variant="outline">{l.duration_months} months</Badge>
                        ) : null}
                        {pay ? <Badge variant="outline">{pay}</Badge> : null}
                        {l.match?.status && l.match.status !== "new" ? (
                          <Badge>{l.match.status}</Badge>
                        ) : null}
                        {l.match?.has_application ? (
                          <Badge variant="secondary">Application tracked</Badge>
                        ) : null}
                        {l.skills.slice(0, 5).map((s) => (
                          <Badge key={s} variant="secondary">
                            {s}
                          </Badge>
                        ))}
                      </div>
                      {l.match?.strengths.length ? (
                        <p className="text-xs text-muted-foreground">{l.match.strengths[0]}</p>
                      ) : null}
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs text-muted-foreground">
                          {l.attribution ?? `Source: ${l.source}`}
                          {l.posted_at ? ` · ${timeAgo(l.posted_at)}` : ""}
                        </span>
                        <div className="flex gap-1">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() =>
                              setState.mutate({
                                id: l.id,
                                status: l.match?.status === "saved" ? "new" : "saved",
                              })
                            }
                          >
                            <BookmarkIcon /> {l.match?.status === "saved" ? "Saved" : "Save"}
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() =>
                              setState.mutate({
                                id: l.id,
                                status: l.match?.status === "dismissed" ? "new" : "dismissed",
                              })
                            }
                          >
                            <EyeOffIcon /> {l.match?.status === "dismissed" ? "Undo" : "Dismiss"}
                          </Button>
                          <Button size="sm" variant="outline" onClick={() => setOpen(l.id)}>
                            Details
                          </Button>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                </li>
              );
            })}
          </ul>
          <nav className="flex items-center justify-between gap-2" aria-label="Pages">
            <Button
              variant="outline"
              size="sm"
              disabled={filters.page <= 1}
              onClick={() => set({ page: filters.page - 1 })}
            >
              Previous
            </Button>
            <span className="text-sm text-muted-foreground">
              Page {filters.page} of {pages}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={filters.page >= pages}
              onClick={() => set({ page: filters.page + 1 })}
            >
              Next
            </Button>
          </nav>
        </>
      ) : null}
      <ListingSheet id={open} onClose={() => setOpen(null)} />
    </div>
  );
}

import {
  BarChart3Icon,
  CompassIcon,
  FileTextIcon,
  InboxIcon,
  ShieldCheckIcon,
  UsersIcon,
  type LucideIcon,
} from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { publicConfig } from "@/lib/config";
import { cn } from "@/lib/utils";

// While sign-in is paused (preview mode) every call to action opens the app directly.
const AUTH = publicConfig.authEnabled;

export const metadata: Metadata = {
  title: { absolute: "CareerPilot AI · Internship outreach you stay in control of" },
};

const FEATURES: { icon: LucideIcon; title: string; body: string }[] = [
  {
    icon: UsersIcon,
    title: "Contacts and companies",
    body: "Keep recruiters, hiring managers and target companies in one place. Add them yourself or import a CSV.",
  },
  {
    icon: InboxIcon,
    title: "Drafts you approve",
    body: "AI prepares personalised emails. You review and approve each one. Nothing is sent without you.",
  },
  {
    icon: FileTextIcon,
    title: "Resumes that fit",
    body: "Store your resumes and match the right one to each opportunity.",
  },
  {
    icon: BarChart3Icon,
    title: "Honest analytics",
    body: "Replies, interviews and follow-ups, counted from your own records. Nothing estimated.",
  },
];

const STEPS = ["AI prepares", "You review", "You approve", "CareerPilot sends"];

/** Public home page. Anyone can see it; the app itself lives under /dashboard. */
export default function LandingPage() {
  return (
    <div className="flex min-h-svh flex-col">
      <header className="border-b">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
            <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <CompassIcon className="size-4" />
            </span>
            <span className="hidden sm:inline">CareerPilot AI</span>
          </Link>
          <nav className="flex items-center gap-2">
            {AUTH ? (
              <Link href="/login" className={buttonVariants({ variant: "ghost" })}>
                Sign in
              </Link>
            ) : null}
            <Link href={AUTH ? "/register" : "/dashboard"} className={buttonVariants()}>
              Get started
            </Link>
          </nav>
        </div>
      </header>

      <main className="flex-1">
        <section className="mx-auto w-full max-w-6xl px-4 py-16 sm:px-6 sm:py-24">
          <div className="mx-auto max-w-3xl text-center">
            <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
              Internship outreach, without losing control
            </h1>
            <p className="mt-5 text-lg text-pretty text-muted-foreground">
              CareerPilot AI organises your contacts, drafts thoughtful emails and tracks every
              reply, while you decide what actually gets sent.
            </p>
            <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
              <Link
                href={AUTH ? "/register" : "/dashboard"}
                className={cn(buttonVariants({ size: "lg" }), "px-6")}
              >
                {AUTH ? "Create a free account" : "Open the app"}
              </Link>
              {AUTH ? (
                <Link
                  href="/login"
                  className={cn(buttonVariants({ variant: "outline", size: "lg" }), "px-6")}
                >
                  I already have an account
                </Link>
              ) : null}
            </div>
          </div>
        </section>

        <section className="mx-auto w-full max-w-6xl px-4 pb-16 sm:px-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {FEATURES.map(({ icon: Icon, title, body }) => (
              <div key={title} className="rounded-xl border bg-card p-5">
                <Icon className="size-5 text-muted-foreground" />
                <h2 className="mt-3 font-medium">{title}</h2>
                <p className="mt-1.5 text-sm text-muted-foreground">{body}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="border-t bg-muted/40">
          <div className="mx-auto w-full max-w-6xl px-4 py-14 sm:px-6">
            <div className="flex items-center gap-2 text-sm font-medium">
              <ShieldCheckIcon className="size-4" />
              Human approval before every send
            </div>
            <ol className="mt-5 grid gap-3 sm:grid-cols-4">
              {STEPS.map((step, index) => (
                <li key={step} className="flex items-center gap-3 rounded-lg border bg-card p-4">
                  <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground">
                    {index + 1}
                  </span>
                  <span className="text-sm font-medium">{step}</span>
                </li>
              ))}
            </ol>
          </div>
        </section>
      </main>

      <footer className="border-t">
        <div className="mx-auto flex w-full max-w-6xl flex-col items-center justify-between gap-2 px-4 py-6 text-sm text-muted-foreground sm:flex-row sm:px-6">
          <span>CareerPilot AI · You stay in control of every email.</span>
          {AUTH ? (
            <div className="flex gap-4">
              <Link href="/login" className="hover:text-foreground">
                Sign in
              </Link>
              <Link href="/register" className="hover:text-foreground">
                Create account
              </Link>
            </div>
          ) : (
            <Link href="/dashboard" className="hover:text-foreground">
              Open the app
            </Link>
          )}
        </div>
      </footer>
    </div>
  );
}

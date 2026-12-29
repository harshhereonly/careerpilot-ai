"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { APP_HOME } from "@/lib/auth/paths";

/** "Sign in" that brings the visitor back to the page they were on. */
export function SignInLink({
  className,
  children = "Sign in",
}: {
  className?: string;
  children?: React.ReactNode;
}) {
  const pathname = usePathname();
  const href =
    pathname && pathname !== APP_HOME ? `/login?next=${encodeURIComponent(pathname)}` : "/login";
  return (
    <Link href={href} className={className}>
      {children}
    </Link>
  );
}

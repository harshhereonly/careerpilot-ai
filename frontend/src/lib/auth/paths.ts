/** Where signed-in users land by default. */
export const APP_HOME = "/dashboard";

/** Sign-in pages, which preview mode redirects into the app. */
export const AUTH_PAGES = ["/login", "/register", "/forgot-password", "/reset-password"];

/** Pages that never need a session. Since sign-in became optional, app pages open too. */
export const PUBLIC_PATHS = ["/login", "/register", "/forgot-password", "/auth"];

/** Pages that make no sense once signed in; they redirect to the app. */
export const SIGNED_OUT_ONLY_PATHS = ["/login", "/register", "/forgot-password"];

function matches(pathname: string, prefixes: string[]): boolean {
  return prefixes.some((prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`));
}

export function isPublicPath(pathname: string): boolean {
  // "/" is the public landing page; it is matched exactly so it never opens the app.
  return pathname === "/" || matches(pathname, PUBLIC_PATHS);
}

export function isSignedOutOnlyPath(pathname: string): boolean {
  return matches(pathname, SIGNED_OUT_ONLY_PATHS);
}

/**
 * Where to go after signing in. Only same-site paths are allowed, so a crafted
 * `?next=https://evil.example` link cannot turn the login page into an open redirect.
 */
export function safeNextPath(value: string | null | undefined): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) {
    return APP_HOME;
  }
  try {
    const url = new URL(value, "http://localhost");
    if (url.origin !== "http://localhost") return APP_HOME;
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return APP_HOME;
  }
}

import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

import { APP_HOME, AUTH_PAGES, isSignedOutOnlyPath } from "@/lib/auth/paths";
import { missingPublicConfig, publicConfig } from "@/lib/config";

/**
 * Runs before every page: refreshes the Supabase session cookies and sends signed-in users
 * away from the sign-in pages. It is not a security gate: the API verifies the token on
 * every request itself.
 */
export async function proxy(request: NextRequest) {
  // Preview mode: sign-in is paused, so the sign-in pages lead into the app instead.
  if (!publicConfig.authEnabled) {
    const { pathname } = request.nextUrl;
    const isAuthPage = AUTH_PAGES.some((p) => pathname === p || pathname.startsWith(`${p}/`));
    return isAuthPage
      ? NextResponse.redirect(new URL(APP_HOME, request.url))
      : NextResponse.next({ request });
  }
  // Without configuration the pages render a setup message instead of redirect loops.
  if (missingPublicConfig().length > 0) return NextResponse.next({ request });

  let response = NextResponse.next({ request });
  const supabase = createServerClient(publicConfig.supabaseUrl, publicConfig.supabaseKey, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll: (cookiesToSet, headers) => {
        for (const { name, value } of cookiesToSet) request.cookies.set(name, value);
        response = NextResponse.next({ request });
        for (const { name, value, options } of cookiesToSet) {
          response.cookies.set(name, value, options);
        }
        for (const [key, value] of Object.entries(headers)) response.headers.set(key, value);
      },
    },
  });

  // getClaims verifies the token signature (against the public JWKS), not just its presence.
  const { data } = await supabase.auth.getClaims();
  const signedIn = Boolean(data?.claims?.sub);
  const { pathname } = request.nextUrl;

  // Signing in is optional: signed-out visitors may open every page. The pages load no data
  // without a session, and the API refuses every data request without a valid token.
  if (signedIn && isSignedOutOnlyPath(pathname)) {
    return redirectKeepingCookies(new URL(APP_HOME, request.url), response);
  }
  return response;
}

function redirectKeepingCookies(url: URL, from: NextResponse): NextResponse {
  const redirect = NextResponse.redirect(url);
  for (const cookie of from.cookies.getAll()) redirect.cookies.set(cookie);
  redirect.headers.set("Cache-Control", "private, no-store");
  return redirect;
}

export const config = {
  matcher: [
    "/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)",
  ],
};

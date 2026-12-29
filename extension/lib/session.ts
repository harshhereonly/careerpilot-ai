/** The CareerPilot session handed over by the web app, kept in extension storage. */

export type Session = { access_token: string; refresh_token: string; expires_at: number; email?: string };

const KEY = "careerpilot.session";

export function isSession(value: unknown): value is Session {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return typeof v.access_token === "string" && typeof v.refresh_token === "string" && typeof v.expires_at === "number";
}

export async function loadSession(): Promise<Session | null> {
  const stored = await chrome.storage.local.get(KEY);
  const value: unknown = stored[KEY];
  return isSession(value) ? value : null;
}

export async function saveSession(session: Session): Promise<void> {
  await chrome.storage.local.set({ [KEY]: session });
}

export async function clearSession(): Promise<void> {
  await chrome.storage.local.remove(KEY);
}

/** Seconds since the epoch, injectable for tests. */
export function needsRefresh(session: Session, now = Date.now() / 1000): boolean {
  return session.expires_at - now < 120;
}

export async function refresh(session: Session, supabaseUrl: string, publishableKey: string): Promise<Session> {
  const response = await fetch(`${supabaseUrl}/auth/v1/token?grant_type=refresh_token`, {
    method: "POST",
    headers: { "Content-Type": "application/json", apikey: publishableKey },
    body: JSON.stringify({ refresh_token: session.refresh_token }),
  });
  if (!response.ok) throw new Error("Your CareerPilot session ended. Connect again.");
  const body = (await response.json()) as { access_token: string; refresh_token: string; expires_at?: number; expires_in?: number; user?: { email?: string } };
  return {
    access_token: body.access_token,
    refresh_token: body.refresh_token,
    expires_at: body.expires_at ?? Math.floor(Date.now() / 1000) + (body.expires_in ?? 3600),
    email: body.user?.email ?? session.email,
  };
}

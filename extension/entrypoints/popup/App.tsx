import { useEffect, useState } from "react";

import { EMPTY_FORM, toCaptureBody, validate, type CaptureForm } from "@/lib/capture";
import { clearSession, loadSession, needsRefresh, refresh, saveSession, type Session } from "@/lib/session";

const API_URL = (import.meta.env.WXT_API_URL ?? "https://careerpilot-api-z9q7.onrender.com").replace(/\/+$/, "");
const APP_URL = (import.meta.env.WXT_APP_URL ?? "https://careerpilot-ai-six-hazel.vercel.app").replace(/\/+$/, "");
const SUPABASE_URL = import.meta.env.WXT_SUPABASE_URL ?? "https://vgbadezmkxkboxpsoiid.supabase.co";
const SUPABASE_KEY = import.meta.env.WXT_SUPABASE_PUBLISHABLE_KEY ?? "";

type Result = { kind: "ok" | "error"; text: string };

const FIELDS: { key: keyof CaptureForm; label: string; type?: string; placeholder?: string }[] = [
  { key: "full_name", label: "Name" },
  { key: "title", label: "Title", placeholder: "Engineering manager" },
  { key: "company_name", label: "Company" },
  { key: "email", label: "Email", type: "email" },
  { key: "profile_url", label: "Profile link", type: "url", placeholder: "https://…" },
  { key: "tags", label: "Tags", placeholder: "comma, separated" },
];

export function App() {
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [form, setForm] = useState<CaptureForm>(EMPTY_FORM);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result | null>(null);

  useEffect(() => {
    void loadSession().then(setSession);
  }, []);

  const token = async (): Promise<string> => {
    if (!session) throw new Error("Not connected.");
    if (!needsRefresh(session)) return session.access_token;
    if (!SUPABASE_KEY) throw new Error("Your session expired. Connect again from CareerPilot.");
    const next = await refresh(session, SUPABASE_URL, SUPABASE_KEY);
    await saveSession(next);
    setSession(next);
    return next.access_token;
  };

  const submit = async () => {
    const problem = validate(form);
    if (problem) return setResult({ kind: "error", text: problem });
    setBusy(true);
    setResult(null);
    try {
      const response = await fetch(`${API_URL}/api/v1/contacts/capture`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${await token()}` },
        body: JSON.stringify(toCaptureBody(form)),
      });
      const body = (await response.json().catch(() => null)) as {
        full_name?: string;
        possible_duplicates?: { full_name: string }[];
        error?: { message: string };
      } | null;
      if (!response.ok) {
        if (response.status === 401) {
          await clearSession();
          setSession(null);
        }
        setResult({ kind: "error", text: body?.error?.message ?? `Could not save (${response.status}).` });
        return;
      }
      const dupes = body?.possible_duplicates ?? [];
      setResult({
        kind: "ok",
        text: `Saved ${body?.full_name ?? "the contact"}.${dupes.length ? ` You may already have them: ${dupes.map((d) => d.full_name).join(", ")}.` : ""}`,
      });
      setForm(EMPTY_FORM);
    } catch (error) {
      setResult({ kind: "error", text: error instanceof Error ? error.message : "Could not reach CareerPilot." });
    } finally {
      setBusy(false);
    }
  };

  if (session === undefined) return <main className="p">Loading…</main>;

  if (session === null)
    return (
      <main className="p stack">
        <h1>CareerPilot Capture</h1>
        <p>Connect to your CareerPilot account to save contacts you type in here.</p>
        <button type="button" onClick={() => void chrome.tabs.create({ url: `${APP_URL}/settings?connect=extension&id=${chrome.runtime.id}` })}>
          Connect
        </button>
        <p className="muted">This extension never reads the pages you visit. You type every detail yourself.</p>
      </main>
    );

  return (
    <main className="p stack">
      <header className="row">
        <h1>Save a contact</h1>
        <button
          type="button"
          className="link"
          onClick={() => {
            void clearSession().then(() => setSession(null));
          }}
        >
          Disconnect
        </button>
      </header>
      {session.email ? <p className="muted">Signed in as {session.email}</p> : null}
      {FIELDS.map((f) => (
        <label key={f.key} className="field">
          <span>{f.label}</span>
          <input
            type={f.type ?? "text"}
            value={form[f.key]}
            placeholder={f.placeholder}
            onChange={(e) => setForm((prev) => ({ ...prev, [f.key]: e.target.value }))}
          />
        </label>
      ))}
      <label className="field">
        <span>Notes</span>
        <textarea rows={3} value={form.notes} onChange={(e) => setForm((prev) => ({ ...prev, notes: e.target.value }))} />
      </label>
      <button type="button" disabled={busy} onClick={() => void submit()}>
        {busy ? "Saving…" : "Save to CareerPilot"}
      </button>
      {result ? <p className={result.kind === "ok" ? "ok" : "error"}>{result.text}</p> : null}
      <p className="muted">Only save people you may contact. Nothing is read from the page.</p>
    </main>
  );
}

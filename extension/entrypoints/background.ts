import { isSession, saveSession } from "@/lib/session";

// The web app's "Connect extension" button sends the signed-in session here. Only pages listed
// in externally_connectable (the CareerPilot app) can send messages at all; we check again.
export default defineBackground(() => {
  const appOrigin = new URL(import.meta.env.WXT_APP_URL ?? "https://careerpilot-ai-six-hazel.vercel.app").origin;
  chrome.runtime.onMessageExternal.addListener((message: unknown, sender, reply) => {
    const origin = sender.origin ?? (sender.url ? new URL(sender.url).origin : "");
    const allowed = origin === appOrigin || origin === "http://localhost:3000";
    const payload = (message as { type?: string; session?: unknown } | null) ?? {};
    if (!allowed || payload.type !== "careerpilot.connect" || !isSession(payload.session)) {
      reply({ ok: false });
      return;
    }
    void saveSession(payload.session).then(() => reply({ ok: true }));
    return true; // reply asynchronously
  });
});

"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { PuzzleIcon } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { publicConfig } from "@/lib/config";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

type ChromeRuntime = {
  sendMessage: (id: string, message: unknown, reply: (response: unknown) => void) => void;
  lastError?: { message?: string };
};

function runtime(): ChromeRuntime | null {
  const chrome = (globalThis as { chrome?: { runtime?: ChromeRuntime } }).chrome;
  return chrome?.runtime?.sendMessage ? chrome.runtime : null;
}

/** Hands the signed-in session to the CareerPilot Capture extension, only when the user clicks. */
export function ExtensionCard() {
  const signedIn = useSignedIn();
  const params = useSearchParams();
  const requested = params.get("connect") === "extension" ? (params.get("id") ?? "") : "";
  const extensionId = publicConfig.extensionId || requested;
  const unknownId = Boolean(
    requested && publicConfig.extensionId && requested !== publicConfig.extensionId,
  );
  const [state, setState] = useState<"idle" | "busy" | "done" | "error">("idle");
  const [message, setMessage] = useState("");

  const connect = async () => {
    const chrome = runtime();
    if (!chrome || !extensionId) {
      setState("error");
      setMessage("Open this page in Chrome with the CareerPilot Capture extension installed.");
      return;
    }
    setState("busy");
    const { data } = await getSupabaseBrowserClient().auth.getSession();
    const session = data.session;
    if (!session) {
      setState("error");
      setMessage("Sign in first.");
      return;
    }
    chrome.sendMessage(
      extensionId,
      {
        type: "careerpilot.connect",
        session: {
          access_token: session.access_token,
          refresh_token: session.refresh_token,
          expires_at: session.expires_at ?? 0,
          email: session.user.email,
        },
      },
      (response) => {
        const ok = (response as { ok?: boolean } | undefined)?.ok;
        setState(ok ? "done" : "error");
        setMessage(
          ok
            ? "Connected. Open the extension to save contacts."
            : (chrome.lastError?.message ?? "The extension did not answer."),
        );
      },
    );
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <PuzzleIcon className="size-4" /> Browser extension
        </CardTitle>
        <CardDescription>
          CareerPilot Capture saves a contact you type in, from any tab. It never reads pages, never
          visits LinkedIn for you and has no access to the sites you browse.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3 text-sm">
        {!signedIn ? (
          <p className="text-muted-foreground">
            {publicConfig.authEnabled
              ? "Available once you sign in."
              : "Available once sign-in is turned on."}
          </p>
        ) : null}
        {unknownId ? (
          <p className="text-destructive">
            The extension asking to connect is not the official CareerPilot extension, so it was not
            connected.
          </p>
        ) : null}
        {!publicConfig.extensionId && requested ? (
          <p className="text-muted-foreground">Connecting to extension {requested}.</p>
        ) : null}
        <Button
          className="w-fit"
          disabled={!signedIn || !extensionId || unknownId || state === "busy"}
          onClick={() => void connect()}
        >
          {state === "done" ? "Connected" : "Connect extension"}
        </Button>
        {message ? (
          <p className={state === "error" ? "text-destructive" : "text-muted-foreground"}>
            {message}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}

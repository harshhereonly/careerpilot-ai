"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import {
  createContext,
  use,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { publicConfig } from "@/lib/config";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

export type AuthUser = { id: string; email: string };

type AuthState =
  | { status: "loading" }
  | { status: "signed-in"; user: AuthUser }
  | { status: "signed-out" }
  | { status: "preview" };

type AuthContextValue = { state: AuthState; signOut: () => Promise<void> };

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Tracks the browser session for the app shell. Signing in is optional: signed-out
 * visitors can open every page, and data loads only once they sign in.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [state, setState] = useState<AuthState>(
    publicConfig.authEnabled ? { status: "loading" } : { status: "preview" },
  );
  const signingOut = useRef(false);

  useEffect(() => {
    if (!publicConfig.authEnabled) return; // preview mode: no session to track
    const supabase = getSupabaseBrowserClient();
    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, session) => {
      setState(
        session
          ? { status: "signed-in", user: { id: session.user.id, email: session.user.email ?? "" } }
          : { status: "signed-out" },
      );
    });
    return () => subscription.unsubscribe();
  }, []);

  useEffect(() => {
    if (state.status !== "signed-out") return;
    queryClient.clear(); // never show one user's cached data to the next
    if (signingOut.current) {
      // Signing out on purpose goes to the public home page.
      signingOut.current = false;
      router.replace("/");
    }
    // Otherwise stay put: signing in is optional, pages work without an account.
  }, [state.status, queryClient, router]);

  const signOut = useCallback(async () => {
    if (!publicConfig.authEnabled) return;
    signingOut.current = true;
    await getSupabaseBrowserClient().auth.signOut();
  }, []);

  const value = useMemo(() => ({ state, signOut }), [state, signOut]);
  return <AuthContext value={value}>{children}</AuthContext>;
}

export function useAuth(): AuthContextValue {
  const value = use(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}

/** True once a session is known. Data queries and saving wait for this. */
export function useSignedIn(): boolean {
  const value = use(AuthContext);
  return value?.state.status === "signed-in";
}

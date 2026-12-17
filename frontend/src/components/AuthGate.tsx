import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { API_BASE } from "../services/api";

type Session = {
  username: string;
  role: "admin" | "operator" | "viewer";
};

export function AuthGate({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const signal = new AbortController();
    async function checkSession() {
      try {
        const response = await fetch(API_BASE + "/auth/me", { signal: signal.signal });
        if (response.ok) {
          const account: Session = await response.json();
          setSession(account);
        } else if (response.status === 401) {
          setSession(null);
        } else {
          throw new Error("Session check failed");
        }
      } catch {
        if (!signal.signal.aborted) {
          setError("The gateway is unavailable.");
          setSession((current) => current ?? null);
        }
      }
    }
    void checkSession();
    const timer = window.setInterval(checkSession, 30_000);
    return () => {
      signal.abort();
      window.clearInterval(timer);
    };
  }, []);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const response = await fetch(API_BASE + "/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: form.get("username"), password: form.get("password") }),
      });
      if (!response.ok) {
        setError(response.status === 401 ? "Invalid username or password." : "Sign-in is unavailable.");
        return;
      }
      setSession(await response.json());
    } catch {
      setError("The gateway is unavailable.");
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setBusy(true);
    setError("");
    try {
      const response = await fetch(API_BASE + "/auth/logout", { method: "POST" });
      if (!response.ok && response.status !== 401) throw new Error("Sign-out failed");
      setSession(null);
    } catch {
      setError("Could not sign out. Try again.");
    } finally {
      setBusy(false);
    }
  }

  if (session) {
    return (
      <>
        <div className="flex justify-end gap-3 bg-slate-950 px-4 py-1 text-sm text-slate-200">
          <span>{session.username} · {session.role}</span>
          <span className="text-amber-300">Simulated dispatch</span>
          <button className="underline" type="button" disabled={busy} onClick={signOut}>Sign out</button>
          {error && <span role="alert">{error}</span>}
        </div>
        {children}
      </>
    );
  }
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-950 p-6 text-slate-100">
      <div className="w-full max-w-sm rounded-xl border border-slate-700 bg-slate-900 p-7">
        <h1 className="mb-5 text-xl font-semibold">Sign in to Perimeter Awareness</h1>
        {session === undefined ? <p role="status">Checking session…</p> : (
          <form className="grid gap-3" onSubmit={signIn}>
            <label className="grid gap-1">
              Username
              <input name="username" autoComplete="username" required maxLength={128}
                className="rounded border border-slate-600 bg-slate-950 px-3 py-2" />
            </label>
            <label className="grid gap-1">
              Password
              <input name="password" type="password" autoComplete="current-password" required maxLength={256}
                className="rounded border border-slate-600 bg-slate-950 px-3 py-2" />
            </label>
            {error && <p role="alert" className="text-red-300">{error}</p>}
            <button disabled={busy} className="rounded bg-cyan-300 px-3 py-2 font-semibold text-slate-950">
              {busy ? "Signing in…" : "Sign in"}
            </button>
          </form>
        )}
      </div>
    </main>
  );
}

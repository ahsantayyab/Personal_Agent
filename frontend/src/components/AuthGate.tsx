import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { getAuthStatus, login, MIN_PASSWORD_LENGTH, setupPassword } from "../api/auth";
import { AUTH_REQUIRED } from "../api/client";

type GateState = "checking" | "setup" | "login" | "open";

/**
 * Shows the app only after login. First run: choose a password (only possible on this computer).
 * If the server can't be reached, the app opens anyway and shows "Offline"; the first API call
 * that answers "Login required" brings this screen back.
 */
export function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<GateState>("checking");

  const check = useCallback(async () => {
    try {
      const status = await getAuthStatus();
      setState(status.setup_required ? "setup" : status.authenticated ? "open" : "login");
    } catch {
      setState("open");
    }
  }, []);

  useEffect(() => {
    void check();
    const onRequired = () => void check();
    window.addEventListener(AUTH_REQUIRED, onRequired);
    return () => window.removeEventListener(AUTH_REQUIRED, onRequired);
  }, [check]);

  if (state === "open") return <>{children}</>;
  if (state === "checking") return <div className="auth-screen" aria-busy="true" />;
  return <AuthForm mode={state} onDone={() => setState("open")} />;
}

function AuthForm({ mode, onDone }: { mode: "setup" | "login"; onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const setup = mode === "setup";

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (setup && password.length < MIN_PASSWORD_LENGTH) {
      setError(`Password must be at least ${MIN_PASSWORD_LENGTH} characters.`);
      return;
    }
    if (setup && password !== repeat) {
      setError("The two passwords are different.");
      return;
    }
    setBusy(true);
    try {
      await (setup ? setupPassword(password) : login(password));
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not log in");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-screen">
      <form className="card auth-card" onSubmit={submit}>
        <div className="auth-logo" aria-hidden="true">
          A
        </div>
        <h1>{setup ? "Welcome to Alexa" : "Welcome back"}</h1>
        <p className="muted">
          {setup
            ? "Choose a password. It keeps your tasks, memories and chats private, also from your phone later."
            : "Enter your password to open Alexa."}
        </p>
        <label className="field">
          <span>Password</span>
          <input
            type="password"
            autoComplete={setup ? "new-password" : "current-password"}
            autoFocus
            value={password}
            maxLength={200}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {setup && (
          <label className="field">
            <span>Repeat password</span>
            <input
              type="password"
              autoComplete="new-password"
              value={repeat}
              maxLength={200}
              onChange={(e) => setRepeat(e.target.value)}
            />
          </label>
        )}
        {error && (
          <p className="action-error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="button primary" disabled={busy || !password}>
          {setup ? "Set password" : "Log in"}
        </button>
        {!setup && (
          <p className="muted small">
            Forgot it? On this computer run <code>.venv/Scripts/python.exe -m app.modules.auth.reset</code> in
            the backend folder. Your data stays.
          </p>
        )}
      </form>
    </div>
  );
}

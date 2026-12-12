import { useCallback, useEffect, useState } from "react";
import { getHealth, type HealthResponse } from "../api/health";

export type ConnectionState = "checking" | "online" | "degraded" | "offline";

const POLL_INTERVAL_MS = 30_000;

/** Polls `/api/health` and reports whether the backend is reachable. */
export function useHealth() {
  const [state, setState] = useState<ConnectionState>("checking");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const result = await getHealth();
      setHealth(result);
      setError(null);
      setState(result.status === "ok" ? "online" : "degraded");
    } catch (err) {
      setHealth(null);
      setError(err instanceof Error ? err.message : "Unknown error");
      setState("offline");
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [refresh]);

  return { state, health, error, refresh };
}

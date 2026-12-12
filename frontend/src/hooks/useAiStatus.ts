import { useCallback, useEffect, useState } from "react";
import { getAiStatus, type AiStatus } from "../api/ai";

const POLL_INTERVAL_MS = 60_000;

/** Whether the local AI model is reachable. `null` while unknown. */
export function useAiStatus() {
  const [status, setStatus] = useState<AiStatus | null>(null);

  const refresh = useCallback(async () => {
    try {
      setStatus(await getAiStatus());
    } catch {
      setStatus(null);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [refresh]);

  return { status, refresh };
}

import type { ConnectionState } from "../hooks/useHealth";

const LABELS: Record<ConnectionState, string> = {
  checking: "Connecting…",
  online: "Online",
  degraded: "Degraded",
  offline: "Offline",
};

export function StatusBadge({ state }: { state: ConnectionState }) {
  return (
    <span className={`status-badge status-${state}`} role="status" aria-live="polite">
      <span className="status-dot" aria-hidden="true" />
      {LABELS[state]}
    </span>
  );
}

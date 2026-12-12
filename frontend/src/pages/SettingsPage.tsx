import { StatusBadge } from "../components/StatusBadge";
import type { useHealth } from "../hooks/useHealth";

type HealthInfo = ReturnType<typeof useHealth>;

export function SettingsPage({ state, health, error, refresh }: HealthInfo) {
  return (
    <section className="card">
      <div className="card-header">
        <h2>Server</h2>
        <StatusBadge state={state} />
      </div>

      {health ? (
        <dl className="details">
          <dt>Application</dt>
          <dd>
            {health.app} v{health.version}
          </dd>
          <dt>Environment</dt>
          <dd>{health.environment}</dd>
          <dt>Database</dt>
          <dd>{health.database === "ok" ? "Connected" : "Error"}</dd>
          <dt>Timezone</dt>
          <dd>{health.timezone}</dd>
          <dt>Server time</dt>
          <dd>{new Date(health.server_time).toLocaleString()}</dd>
        </dl>
      ) : (
        <p className="muted">{error ?? "Checking server…"}</p>
      )}

      <button type="button" className="button" onClick={() => void refresh()}>
        Check again
      </button>
    </section>
  );
}

import type { AiStatus } from "../api/ai";
import { StatusBadge } from "../components/StatusBadge";
import type { useHealth } from "../hooks/useHealth";

type HealthInfo = ReturnType<typeof useHealth>;

interface SettingsPageProps extends HealthInfo {
  aiStatus: AiStatus | null;
  refreshAi: () => Promise<void>;
}

export function SettingsPage({ state, health, error, refresh, aiStatus, refreshAi }: SettingsPageProps) {
  const aiState = !aiStatus
    ? "checking"
    : aiStatus.available && aiStatus.model_installed
      ? "online"
      : aiStatus.available
        ? "degraded"
        : "offline";

  return (
    <div className="stack">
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

      <section className="card">
        <div className="card-header">
          <h2>AI model</h2>
          <StatusBadge state={aiState} />
        </div>

        {aiStatus ? (
          <dl className="details">
            <dt>Runtime</dt>
            <dd>{aiStatus.provider}</dd>
            <dt>Model</dt>
            <dd>{aiStatus.model}</dd>
            <dt>Installed</dt>
            <dd>{aiStatus.installed_models.length ? aiStatus.installed_models.join(", ") : "None"}</dd>
            {aiStatus.error && (
              <>
                <dt>Problem</dt>
                <dd>{aiStatus.error}</dd>
              </>
            )}
          </dl>
        ) : (
          <p className="muted">Checking AI model…</p>
        )}
        <p className="muted small">
          The model is set with <code>AURA_AI_MODEL</code> in <code>.env</code>.
        </p>

        <button type="button" className="button" onClick={() => void refreshAi()}>
          Check again
        </button>
      </section>
    </div>
  );
}

import { useState } from "react";
import type { AiStatus } from "../api/ai";
import { StatusBadge } from "../components/StatusBadge";
import type { useHealth } from "../hooks/useHealth";
import { useVoice, VOICE_LANGUAGES } from "../hooks/voice";

type HealthInfo = ReturnType<typeof useHealth>;

interface SettingsPageProps extends HealthInfo {
  aiStatus: AiStatus | null;
  refreshAi: () => Promise<void>;
}

function VoiceCard() {
  const voice = useVoice();
  return (
    <section className="card">
      <div className="card-header">
        <h2>Voice</h2>
      </div>
      {!voice.canListen && (
        <p className="muted">This browser has no speech recognition. Use Chrome or Edge.</p>
      )}
      <label className="setting-row">
        <input
          type="checkbox"
          checked={voice.settings.speakReplies}
          onChange={(e) => voice.updateSettings({ speakReplies: e.target.checked })}
        />
        <span>Always speak AURA's replies and reminders aloud</span>
      </label>
      <p className="muted small">
        When you talk to AURA with the 🎤 button, it always answers by voice.
      </p>
      <label className="setting-row column">
        <span>Language</span>
        <select
          value={voice.settings.lang}
          onChange={(e) => voice.updateSettings({ lang: e.target.value })}
        >
          {VOICE_LANGUAGES.map((l) => (
            <option key={l.value} value={l.value}>
              {l.label}
            </option>
          ))}
        </select>
      </label>
      <button
        type="button"
        className="button"
        disabled={!voice.canSpeak}
        onClick={() => voice.speak("Hello! I'm AURA. Main aapke kaam yaad rakhoongi.")}
      >
        Test voice
      </button>
      <p className="muted small">
        Privacy: Chrome and Edge send microphone audio to Google or Microsoft to turn it into text.
        A fully private local option (Whisper) is planned.
      </p>
    </section>
  );
}

function NotificationsCard() {
  const supported = "Notification" in window;
  const [permission, setPermission] = useState(supported ? Notification.permission : "denied");
  return (
    <section className="card">
      <div className="card-header">
        <h2>Reminders</h2>
      </div>
      <p className="muted">
        Windows notifications come from the AURA server, so they appear even when this page is
        closed, as long as AURA is running.
      </p>
      {supported && permission !== "granted" && (
        <button
          type="button"
          className="button"
          onClick={() => void Notification.requestPermission().then(setPermission)}
        >
          Also allow browser notifications
        </button>
      )}
      {permission === "granted" && <p className="muted small">Browser notifications: allowed ✅</p>}
    </section>
  );
}

function AlwaysOnCard() {
  return (
    <section className="card">
      <div className="card-header">
        <h2>Run 24/7</h2>
      </div>
      <p className="muted">
        To keep reminders working, AURA must keep running. Install the auto-start task once
        (PowerShell, in the project folder):
      </p>
      <pre className="code-block">.\scripts\install-autostart.ps1</pre>
      <p className="muted small">
        It starts AURA at login and restarts it if it crashes. Reminders can't fire while the
        laptop is asleep or shut down; missed ones are shown when it wakes up.
      </p>
    </section>
  );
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
    <div className="stack page">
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

      <VoiceCard />
      <NotificationsCard />
      <AlwaysOnCard />
    </div>
  );
}

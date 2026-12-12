import { useState } from "react";
import { announceActionDone, approveAction, rejectAction, type Action } from "../api/actions";
import type { Recurrence } from "../api/tasks";
import { formatDateTime, fromLocalInput, toLocalInput } from "../lib/time";

interface ActionCardProps {
  action: Action;
  onChange: (action: Action) => void;
  onResult?: (message: string) => void;
}

const KIND_LABEL: Record<string, string> = {
  create_task: "Add task",
  open_url: "Open website",
  youtube_search: "YouTube",
  save_memory: "Remember",
  forget_memory: "Forget",
  apply_plan: "Day plan",
  reschedule_task: "Reschedule",
};

/** The approval card: "Kya mein ye kaam kar loon?" Nothing happens until the user says yes. */
export function ActionCard({ action, onChange, onResult }: ActionCardProps) {
  const payload = action.payload as Record<string, string | null | boolean>;
  const [title, setTitle] = useState(String(payload.title ?? ""));
  const [when, setWhen] = useState(toLocalInput(payload.scheduled_at as string | null));
  const [recurrence, setRecurrence] = useState<Recurrence>((payload.recurrence as Recurrence) ?? "none");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isTask = action.kind === "create_task";

  async function decide(approve: boolean) {
    setBusy(true);
    setError(null);
    try {
      let updated: Action;
      if (approve) {
        const edits = isTask
          ? { title: title.trim(), scheduled_at: fromLocalInput(when), recurrence }
          : undefined;
        updated = await approveAction(action.id, edits);
      } else {
        updated = await rejectAction(action.id);
      }
      onChange(updated);
      announceActionDone(updated);
      if (updated.status === "done") onResult?.("Ho gaya. " + (updated.verification_note ?? ""));
      if (updated.status === "failed") onResult?.("Ye kaam nahi ho saka.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={`action-card action-${action.status}`} aria-label="Approval card">
      <div className="action-header">
        <span className="action-kind">{KIND_LABEL[action.kind] ?? action.kind}</span>
        {action.risk === "high" && <span className="action-risk">Important</span>}
      </div>

      {action.status === "awaiting" ? (
        <>
          {isTask ? (
            <div className="action-form">
              <label>
                <span>Task</span>
                <input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
              </label>
              <label>
                <span>When</span>
                <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
              </label>
              <label>
                <span>Repeat</span>
                <select value={recurrence} onChange={(e) => setRecurrence(e.target.value as Recurrence)}>
                  <option value="none">Once</option>
                  <option value="daily">Every day</option>
                  <option value="weekly">Every week</option>
                </select>
              </label>
            </div>
          ) : (
            <p className="action-summary">{action.summary}</p>
          )}
          {error && <p className="action-error">{error}</p>}
          <div className="action-buttons">
            <button
              type="button"
              className="button primary"
              disabled={busy || (isTask && !title.trim())}
              onClick={() => void decide(true)}
            >
              {busy ? "Working…" : "Haan, kar do"}
            </button>
            <button type="button" className="button" disabled={busy} onClick={() => void decide(false)}>
              Nahi
            </button>
          </div>
        </>
      ) : (
        <div className="action-outcome">
          <p className="action-summary">{action.summary}</p>
          {action.status === "done" && (
            <p className={action.verified ? "action-ok" : "action-warn"}>
              {action.verified ? "✅ Ho gaya — verified" : "⚠️ Done, but couldn't verify"}
              {action.verification_note && <span>: {action.verification_note}</span>}
            </p>
          )}
          {action.status === "failed" && <p className="action-error">❌ Failed: {action.error}</p>}
          {action.status === "rejected" && <p className="muted">Cancelled — nothing was done.</p>}
          {action.status === "executing" && <p className="muted">Working…</p>}
          {action.kind === "create_task" && action.status === "done" && typeof payload.scheduled_at === "string" && (
            <p className="muted small">Reminder: {formatDateTime(payload.scheduled_at)}</p>
          )}
        </div>
      )}
    </div>
  );
}

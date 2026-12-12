import { useNotifications } from "../hooks/useNotifications";
import { formatTime } from "../lib/time";
import { Icon } from "./Icon";

const ICON = { reminder: "⏰", follow_up: "✅", missed: "⚠️" } as Record<string, string>;
const MAX_VISIBLE = 3;

export function NotificationToasts() {
  const { items, act } = useNotifications();
  if (items.length === 0) return null;

  return (
    <div className="toasts" aria-live="polite">
      {items.slice(0, MAX_VISIBLE).map((n) => (
        <div key={n.id} className={`toast toast-${n.kind}`} role="alert">
          <div className="toast-head">
            <span className="toast-icon" aria-hidden="true">
              {ICON[n.kind] ?? "🔔"}
            </span>
            <strong>{n.title}</strong>
            <span className="toast-time">{formatTime(n.created_at)}</span>
            <button
              type="button"
              className="icon-button"
              aria-label="Dismiss"
              onClick={() => void act(n, "dismiss")}
            >
              <Icon name="close" size={16} />
            </button>
          </div>
          <p>{n.body}</p>
          {n.task_id !== null && (
            <div className="toast-actions">
              <button type="button" className="button primary" onClick={() => void act(n, "done")}>
                Done
              </button>
              <button type="button" className="button" onClick={() => void act(n, "snooze")}>
                Snooze 10 min
              </button>
              <button type="button" className="button" onClick={() => void act(n, "skip")}>
                Skip
              </button>
            </div>
          )}
        </div>
      ))}
      {items.length > MAX_VISIBLE && (
        <p className="toast-more">+{items.length - MAX_VISIBLE} more reminders</p>
      )}
    </div>
  );
}

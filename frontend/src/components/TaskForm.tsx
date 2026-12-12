import { useState, type FormEvent } from "react";
import { announceTasksChanged, createTask, type Priority, type Recurrence } from "../api/tasks";
import { fromLocalInput, toLocalInput } from "../lib/time";

export const DURATIONS = [15, 30, 45, 60, 90, 120, 180, 240];

export function formatMinutes(minutes: number) {
  if (minutes < 60) return `${minutes} min`;
  const hours = minutes / 60;
  return `${Number.isInteger(hours) ? hours : hours.toFixed(1)} h`;
}

/** Add a task directly (pressing "Add" is the user's own action, so no approval card). */
export function TaskForm({ defaultDate }: { defaultDate?: Date }) {
  const initialWhen = () => {
    if (!defaultDate) return "";
    const date = new Date(defaultDate);
    date.setHours(9, 0, 0, 0);
    if (date < new Date()) date.setTime(Date.now() + 60 * 60_000);
    date.setSeconds(0, 0);
    return toLocalInput(date.toISOString());
  };

  const [title, setTitle] = useState("");
  const [when, setWhen] = useState(initialWhen);
  const [recurrence, setRecurrence] = useState<Recurrence>("none");
  const [priority, setPriority] = useState<Priority>("normal");
  const [duration, setDuration] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await createTask({
        title: title.trim(),
        scheduled_at: fromLocalInput(when),
        recurrence,
        priority,
        duration_minutes: duration ? Number(duration) : null,
      });
      setTitle("");
      setDuration("");
      announceTasksChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add task");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="task-form" onSubmit={submit}>
      <input
        aria-label="New task"
        placeholder="New task…"
        value={title}
        maxLength={200}
        onChange={(e) => setTitle(e.target.value)}
      />
      <input
        aria-label="Date and time"
        type="datetime-local"
        value={when}
        onChange={(e) => setWhen(e.target.value)}
      />
      <select
        aria-label="Repeat"
        value={recurrence}
        onChange={(e) => setRecurrence(e.target.value as Recurrence)}
      >
        <option value="none">Once</option>
        <option value="daily">Daily</option>
        <option value="weekly">Weekly</option>
      </select>
      <select aria-label="Priority" value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
        <option value="high">Important</option>
        <option value="normal">Normal</option>
        <option value="low">Low</option>
      </select>
      <select aria-label="Duration" value={duration} onChange={(e) => setDuration(e.target.value)}>
        <option value="">Duration</option>
        {DURATIONS.map((m) => (
          <option key={m} value={m}>
            {formatMinutes(m)}
          </option>
        ))}
      </select>
      <button type="submit" className="button primary" disabled={busy || !title.trim()}>
        Add
      </button>
      {error && <p className="action-error">{error}</p>}
    </form>
  );
}

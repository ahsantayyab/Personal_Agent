import { useState, type FormEvent } from "react";
import { announceTasksChanged, createTask, type Recurrence } from "../api/tasks";
import { fromLocalInput, toLocalInput } from "../lib/time";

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
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await createTask({ title: title.trim(), scheduled_at: fromLocalInput(when), recurrence });
      setTitle("");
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
      <button type="submit" className="button primary" disabled={busy || !title.trim()}>
        Add
      </button>
      {error && <p className="action-error">{error}</p>}
    </form>
  );
}

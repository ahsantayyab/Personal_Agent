import { useState } from "react";
import {
  announceTasksChanged,
  completeTask,
  deleteTask,
  reopenTask,
  skipTask,
  updateTask,
  type Priority,
  type Task,
} from "../api/tasks";
import { formatDateTime, formatTime, fromLocalInput, toLocalInput } from "../lib/time";
import { Icon } from "./Icon";
import { DURATIONS, formatMinutes } from "./TaskForm";

const REPEAT_LABEL = { none: "", daily: "Every day", weekly: "Every week" } as const;

function TaskEditor({ task, onClose }: { task: Task; onClose: () => void }) {
  const [title, setTitle] = useState(task.title);
  const [when, setWhen] = useState(toLocalInput(task.scheduled_at));
  const [priority, setPriority] = useState<Priority>(task.priority);
  const [duration, setDuration] = useState(task.duration_minutes ? String(task.duration_minutes) : "");
  const [category, setCategory] = useState(task.category);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const durations = task.duration_minutes && !DURATIONS.includes(task.duration_minutes)
    ? [...DURATIONS, task.duration_minutes].sort((a, b) => a - b)
    : DURATIONS;

  async function save() {
    setBusy(true);
    setError(null);
    try {
      const scheduled = fromLocalInput(when);
      const timeChanged = when !== toLocalInput(task.scheduled_at);
      await updateTask(task.id, {
        title: title.trim(),
        priority,
        category: category.trim(),
        ...(duration ? { duration_minutes: Number(duration) } : {}),
        ...(timeChanged ? (scheduled ? { scheduled_at: scheduled } : { clear_schedule: true }) : {}),
      });
      announceTasksChanged();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="task-row task-editing">
      <div className="task-edit-grid">
        <input aria-label="Task title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
        <input aria-label="Task time" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
        <select aria-label="Task priority" value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
          <option value="high">Important</option>
          <option value="normal">Normal</option>
          <option value="low">Low</option>
        </select>
        <select aria-label="Task duration" value={duration} onChange={(e) => setDuration(e.target.value)}>
          <option value="">Duration</option>
          {durations.map((m) => (
            <option key={m} value={m}>
              {formatMinutes(m)}
            </option>
          ))}
        </select>
        <input
          aria-label="Task category"
          placeholder="Category (e.g. study)"
          value={category}
          maxLength={40}
          onChange={(e) => setCategory(e.target.value)}
        />
        <div className="task-edit-buttons">
          <button type="button" className="button primary" disabled={busy || !title.trim()} onClick={() => void save()}>
            Save
          </button>
          <button type="button" className="button" disabled={busy} onClick={onClose}>
            Cancel
          </button>
        </div>
      </div>
      {error && <p className="action-error">{error}</p>}
    </li>
  );
}

export function TaskRow({ task, showDate = true }: { task: Task; showDate?: boolean }) {
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const overdue =
    task.status === "pending" && task.scheduled_at !== null && new Date(task.scheduled_at) < new Date();

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    try {
      await action();
      announceTasksChanged();
    } finally {
      setBusy(false);
    }
  }

  if (editing) return <TaskEditor task={task} onClose={() => setEditing(false)} />;

  return (
    <li className={`task-row task-${task.status}${overdue ? " task-overdue" : ""}`}>
      <button
        type="button"
        className="task-check"
        aria-label={task.status === "done" ? `Mark "${task.title}" as not done` : `Mark "${task.title}" as done`}
        disabled={busy}
        onClick={() => void run(() => (task.status === "pending" ? completeTask(task.id) : reopenTask(task.id)))}
      >
        {task.status === "done" && <Icon name="done" size={16} />}
      </button>

      <div className="task-main">
        <span className="task-title">
          {task.priority === "high" && <span className="badge badge-high">Important</span>}
          {task.title}
        </span>
        <span className="task-meta">
          {task.scheduled_at
            ? showDate
              ? formatDateTime(task.scheduled_at)
              : formatTime(task.scheduled_at)
            : "Anytime"}
          {task.time_flexible && task.status === "pending" && " (time not fixed yet)"}
          {task.duration_minutes && ` · ${formatMinutes(task.duration_minutes)}`}
          {task.recurrence !== "none" && ` · ${REPEAT_LABEL[task.recurrence]}`}
          {task.category && ` · ${task.category}`}
          {task.priority === "low" && " · low priority"}
          {overdue && " · overdue"}
          {task.status === "skipped" && " · skipped"}
        </span>
      </div>

      <div className="task-actions">
        {task.status === "pending" && (
          <button type="button" className="icon-button" disabled={busy} onClick={() => setEditing(true)}>
            Edit
          </button>
        )}
        {task.status === "pending" && (
          <button
            type="button"
            className="icon-button"
            disabled={busy}
            onClick={() => void run(() => skipTask(task.id))}
          >
            Skip
          </button>
        )}
        <button
          type="button"
          className="icon-button danger"
          aria-label={`Delete "${task.title}"`}
          disabled={busy}
          onClick={() => {
            if (window.confirm(`Delete "${task.title}"?`)) void run(() => deleteTask(task.id));
          }}
        >
          <Icon name="trash" size={18} />
        </button>
      </div>
    </li>
  );
}

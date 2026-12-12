import { useState } from "react";
import {
  announceTasksChanged,
  completeTask,
  deleteTask,
  reopenTask,
  skipTask,
  type Task,
} from "../api/tasks";
import { formatDateTime, formatTime } from "../lib/time";
import { Icon } from "./Icon";

const REPEAT_LABEL = { none: "", daily: "Every day", weekly: "Every week" } as const;

export function TaskRow({ task, showDate = true }: { task: Task; showDate?: boolean }) {
  const [busy, setBusy] = useState(false);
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
        <span className="task-title">{task.title}</span>
        <span className="task-meta">
          {task.scheduled_at
            ? showDate
              ? formatDateTime(task.scheduled_at)
              : formatTime(task.scheduled_at)
            : "Anytime"}
          {task.recurrence !== "none" && ` · ${REPEAT_LABEL[task.recurrence]}`}
          {overdue && " · overdue"}
          {task.status === "skipped" && " · skipped"}
        </span>
      </div>

      <div className="task-actions">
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

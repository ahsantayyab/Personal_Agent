import { TaskForm } from "../components/TaskForm";
import { TaskRow } from "../components/TaskRow";
import { useTasks } from "../hooks/useTasks";
import { addDays, startOfDay } from "../lib/time";
import type { Task } from "../api/tasks";

function Section({ title, tasks }: { title: string; tasks: Task[] }) {
  if (tasks.length === 0) return null;
  return (
    <section className="task-section">
      <h3>
        {title} <span className="muted">({tasks.length})</span>
      </h3>
      <ul className="task-list">
        {tasks.map((task) => (
          <TaskRow key={task.id} task={task} />
        ))}
      </ul>
    </section>
  );
}

export function TasksPage() {
  const pending = useTasks({ status: "pending" });
  const done = useTasks({ status: "done" });

  const now = new Date();
  const tomorrow = addDays(startOfDay(now), 1);
  const timed = pending.tasks.filter((t) => t.scheduled_at);
  const overdue = timed.filter((t) => new Date(t.scheduled_at!) < now);
  const today = timed.filter((t) => new Date(t.scheduled_at!) >= now && new Date(t.scheduled_at!) < tomorrow);
  const upcoming = timed.filter((t) => new Date(t.scheduled_at!) >= tomorrow);
  const anytime = pending.tasks.filter((t) => !t.scheduled_at);
  const recentDone = [...done.tasks]
    .sort((a, b) => (b.completed_at ?? "").localeCompare(a.completed_at ?? ""))
    .slice(0, 10);

  return (
    <div className="stack page">
      <section className="card">
        <h2 className="section-title">Add a task</h2>
        <TaskForm />
        <p className="muted small">
          Or just tell Alexa in chat: “Kal 5 baje Ali ko call karni hai”.
        </p>
      </section>

      <section className="card">
        {pending.error && <p className="action-error">{pending.error}</p>}
        {!pending.loading && pending.tasks.length === 0 && (
          <p className="muted">No pending tasks. 🎉</p>
        )}
        <Section title="Overdue" tasks={overdue} />
        <Section title="Today" tasks={today} />
        <Section title="Upcoming" tasks={upcoming} />
        <Section title="Anytime" tasks={anytime} />
        <Section title="Recently completed" tasks={recentDone} />
      </section>
    </div>
  );
}

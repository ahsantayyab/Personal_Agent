import { useMemo, useState } from "react";
import type { Action } from "../api/actions";
import { proposePlan } from "../api/planning";
import { ActionCard } from "../components/ActionCard";
import { Icon } from "../components/Icon";
import { Markdown } from "../components/Markdown";
import { TaskForm } from "../components/TaskForm";
import { TaskRow } from "../components/TaskRow";
import { useTasks } from "../hooks/useTasks";
import { addDays, sameDay, startOfDay } from "../lib/time";

const dateKey = (day: Date) =>
  `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;

/** "Plan this day": Alexa proposes times for the day's tasks and anytime tasks; nothing changes until "Haan". */
function PlanDay({ day }: { day: Date }) {
  const [proposal, setProposal] = useState<{ action: Action | null; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const past = startOfDay(day) < startOfDay(new Date());

  async function plan() {
    setBusy(true);
    setError(null);
    try {
      const result = await proposePlan(dateKey(day));
      setProposal({ action: result.action, text: result.text });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not make a plan");
    } finally {
      setBusy(false);
    }
  }

  if (past) return null;
  return (
    <div className="plan-day">
      {!proposal && (
        <button type="button" className="button" disabled={busy} onClick={() => void plan()}>
          {busy ? "Planning…" : "✨ Plan this day"}
        </button>
      )}
      {error && <p className="action-error">{error}</p>}
      {proposal && !proposal.action && (
        <p className="muted">No tasks to plan yet. Add tasks (with or without a time) first.</p>
      )}
      {proposal?.action && (
        <>
          <Markdown text={proposal.text} />
          <ActionCard
            action={proposal.action}
            onChange={(action) => setProposal((p) => (p ? { ...p, action } : p))}
          />
          {proposal.action.status !== "awaiting" && (
            <button type="button" className="button" onClick={() => setProposal(null)}>
              Plan again
            </button>
          )}
        </>
      )}
    </div>
  );
}

/** Alexa's own calendar: a week strip and the agenda for the selected day. */
export function CalendarPage() {
  const [weekStart, setWeekStart] = useState(() => startOfDay(new Date()));
  const [selected, setSelected] = useState(() => startOfDay(new Date()));
  const days = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(weekStart, i)), [weekStart]);

  const { tasks, loading, error } = useTasks({
    start: weekStart.toISOString(),
    end: addDays(weekStart, 7).toISOString(),
  });

  const dayTasks = tasks.filter((t) => t.scheduled_at && sameDay(new Date(t.scheduled_at), selected));
  const countFor = (day: Date) =>
    tasks.filter((t) => t.status === "pending" && t.scheduled_at && sameDay(new Date(t.scheduled_at), day)).length;

  const moveWeek = (offset: number) => {
    const next = addDays(weekStart, offset * 7);
    setWeekStart(next);
    setSelected(next);
  };

  return (
    <div className="stack page">
      <section className="card">
        <div className="week-header">
          <button type="button" className="icon-button" aria-label="Previous week" onClick={() => moveWeek(-1)}>
            <Icon name="chevronLeft" size={20} />
          </button>
          <h2>
            {days[0].toLocaleDateString([], { day: "numeric", month: "short" })} –{" "}
            {days[6].toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" })}
          </h2>
          <button type="button" className="icon-button" aria-label="Next week" onClick={() => moveWeek(1)}>
            <Icon name="chevronRight" size={20} />
          </button>
        </div>

        <div className="week-strip" role="tablist" aria-label="Days">
          {days.map((day) => {
            const count = countFor(day);
            return (
              <button
                key={day.toISOString()}
                type="button"
                role="tab"
                aria-selected={sameDay(day, selected)}
                className={`day-pill${sameDay(day, selected) ? " selected" : ""}${sameDay(day, new Date()) ? " today" : ""}`}
                onClick={() => setSelected(day)}
              >
                <span className="day-name">{day.toLocaleDateString([], { weekday: "short" })}</span>
                <span className="day-number">{day.getDate()}</span>
                <span className="day-dot" aria-label={`${count} tasks`}>
                  {count > 0 ? count : ""}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      <section className="card">
        <h2 className="section-title">
          {sameDay(selected, new Date())
            ? "Today"
            : selected.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" })}
        </h2>
        <PlanDay key={selected.toISOString()} day={selected} />
        {error && <p className="action-error">{error}</p>}
        {!loading && dayTasks.length === 0 && (
          <p className="muted">Nothing planned. Add a task below or tell Alexa in chat.</p>
        )}
        <ul className="task-list">
          {dayTasks.map((task) => (
            <TaskRow key={task.id} task={task} showDate={false} />
          ))}
        </ul>
        <TaskForm key={selected.toISOString()} defaultDate={selected} />
      </section>
    </div>
  );
}

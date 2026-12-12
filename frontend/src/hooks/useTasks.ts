import { useCallback, useEffect, useState } from "react";
import { listTasks, TASKS_CHANGED, type Task, type TaskStatus } from "../api/tasks";

interface Query {
  status?: TaskStatus;
  start?: string;
  end?: string;
}

/** Loads tasks and reloads whenever something announces a change. */
export function useTasks(query: Query) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const { status, start, end } = query;

  const reload = useCallback(async () => {
    try {
      setTasks(await listTasks({ status, start, end }));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load tasks");
    } finally {
      setLoading(false);
    }
  }, [status, start, end]);

  useEffect(() => {
    void reload();
    const onChange = () => void reload();
    window.addEventListener(TASKS_CHANGED, onChange);
    const timer = setInterval(onChange, 60_000);
    return () => {
      window.removeEventListener(TASKS_CHANGED, onChange);
      clearInterval(timer);
    };
  }, [reload]);

  return { tasks, loading, error, reload };
}

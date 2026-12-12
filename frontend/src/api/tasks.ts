import { apiGet, apiRequest } from "./client";

export type TaskStatus = "pending" | "done" | "skipped";
export type Recurrence = "none" | "daily" | "weekly";
export type Priority = "low" | "normal" | "high";

export interface Task {
  id: number;
  title: string;
  notes: string;
  scheduled_at: string | null;
  duration_minutes: number | null;
  status: TaskStatus;
  recurrence: Recurrence;
  priority: Priority;
  category: string;
  /** Day given without a time: the time is a placeholder the day planner may move. */
  time_flexible: boolean;
  created_at: string;
  completed_at: string | null;
  next_reminder_at: string | null;
}

export interface TaskInput {
  title: string;
  scheduled_at?: string | null;
  duration_minutes?: number | null;
  recurrence?: Recurrence;
  notes?: string;
  priority?: Priority;
  category?: string;
  clear_schedule?: boolean;
}

export function listTasks(params: { status?: TaskStatus; start?: string; end?: string } = {}) {
  const query = new URLSearchParams(
    Object.entries(params).filter((entry): entry is [string, string] => Boolean(entry[1])),
  ).toString();
  return apiGet<Task[]>(`/tasks${query ? `?${query}` : ""}`);
}

export const createTask = (input: TaskInput) => apiRequest<Task>("POST", "/tasks", input);
export const updateTask = (id: number, input: Partial<TaskInput>) =>
  apiRequest<Task>("PATCH", `/tasks/${id}`, input);
export const completeTask = (id: number) => apiRequest<Task>("POST", `/tasks/${id}/complete`);
export const skipTask = (id: number) => apiRequest<Task>("POST", `/tasks/${id}/skip`);
export const reopenTask = (id: number) => apiRequest<Task>("POST", `/tasks/${id}/reopen`);
export const snoozeTask = (id: number, minutes = 10) =>
  apiRequest<Task>("POST", `/tasks/${id}/snooze`, { minutes });
export const deleteTask = (id: number) => apiRequest<void>("DELETE", `/tasks/${id}`);

/** Tell open pages (Calendar, Tasks) to reload after something changed tasks. */
export const TASKS_CHANGED = "alexa:tasks-changed";
export const announceTasksChanged = () => window.dispatchEvent(new Event(TASKS_CHANGED));

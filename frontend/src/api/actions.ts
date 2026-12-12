import { apiGet, apiRequest } from "./client";

export type ActionStatus = "awaiting" | "executing" | "done" | "failed" | "rejected";

export interface Action {
  id: number;
  kind: "create_task" | "open_url" | "youtube_search" | string;
  summary: string;
  payload: Record<string, unknown>;
  risk: "low" | "high";
  status: ActionStatus;
  result: Record<string, unknown> | null;
  verified: boolean | null;
  verification_note: string | null;
  error: string | null;
  created_at: string;
  decided_at: string | null;
  completed_at: string | null;
}

export const getAction = (id: number) => apiGet<Action>(`/actions/${id}`);
export const listActions = () => apiGet<Action[]>("/actions");
export const approveAction = (id: number, edits?: Record<string, unknown>) =>
  apiRequest<Action>("POST", `/actions/${id}/approve`, { edits: edits ?? null }, 30_000);
export const rejectAction = (id: number) => apiRequest<Action>("POST", `/actions/${id}/reject`);

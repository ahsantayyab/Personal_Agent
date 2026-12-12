import type { Action } from "./actions";
import { apiGet, apiRequest } from "./client";

export interface Preferences {
  day_start: string;
  day_end: string;
  break_minutes: number;
  default_duration: number;
  planning_enabled: boolean;
  planning_time: string;
  quiet_enabled: boolean;
  quiet_start: string;
  quiet_end: string;
}

export interface PlanItem {
  task_id: number;
  title: string;
  start: string;
  end: string;
  fixed: boolean;
}

export interface Plan {
  id: number;
  date: string;
  status: "proposed" | "approved" | "rejected" | "replaced";
  items: PlanItem[];
  unplaced: { task_id: number; title: string }[];
}

export const getPreferences = () => apiGet<Preferences>("/preferences");
export const updatePreferences = (changes: Partial<Preferences>) =>
  apiRequest<Preferences>("PATCH", "/preferences", changes);

/** Ask for a plan for a day ("YYYY-MM-DD"). Nothing changes until the returned action is approved. */
export const proposePlan = (date: string, start?: string) =>
  apiRequest<{ plan: Plan; action: Action | null; text: string }>("POST", "/plans/propose", { date, start });

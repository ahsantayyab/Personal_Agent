import { apiGet, apiRequest } from "./client";

export interface AuraNotification {
  id: number;
  kind: "reminder" | "follow_up" | "missed" | "info" | string;
  title: string;
  body: string;
  task_id: number | null;
  created_at: string;
  read_at: string | null;
}

export const listUnreadNotifications = () =>
  apiGet<AuraNotification[]>("/notifications?unread_only=true");
export const markNotificationRead = (id: number) =>
  apiRequest<AuraNotification>("POST", `/notifications/${id}/read`);

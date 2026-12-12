import { useCallback, useEffect, useRef, useState } from "react";
import {
  listUnreadNotifications,
  markNotificationRead,
  type AlexaNotification,
} from "../api/notifications";
import { announceTasksChanged, completeTask, skipTask, snoozeTask } from "../api/tasks";
import { useVoice } from "./voice";

const POLL_MS = 15_000;

export type NotificationAction = "done" | "snooze" | "skip" | "dismiss";

/**
 * Shows reminders created by the backend scheduler.
 * (Windows toasts are sent by the backend itself, so they appear even with the app closed.)
 */
export function useNotifications() {
  const [items, setItems] = useState<AlexaNotification[]>([]);
  const seen = useRef<Set<number> | null>(null);
  const voice = useVoice();
  const speakRef = useRef(voice.speak);
  const speakEnabled = useRef(voice.settings.speakReplies);
  speakRef.current = voice.speak;
  // Reminders are spoken when replies are spoken or hands-free voice is on.
  speakEnabled.current = voice.settings.speakReplies || voice.mode !== "off";

  const refresh = useCallback(async () => {
    let unread: AlexaNotification[];
    try {
      unread = await listUnreadNotifications();
    } catch {
      return;
    }
    const firstLoad = seen.current === null;
    seen.current ??= new Set();
    const fresh = unread.filter((n) => !seen.current!.has(n.id));
    fresh.forEach((n) => seen.current!.add(n.id));
    setItems(unread);

    if (firstLoad || fresh.length === 0) return;
    announceTasksChanged();
    const newest = fresh[0];
    if (speakEnabled.current) void speakRef.current(`Reminder! ${newest.title}. ${newest.body}`);
    if ("Notification" in window && Notification.permission === "granted" && document.hidden) {
      new Notification(`Alexa: ${newest.title}`, { body: newest.body, tag: `alexa-${newest.id}` });
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), POLL_MS);
    return () => clearInterval(timer);
  }, [refresh]);

  const act = useCallback(
    async (notification: AlexaNotification, action: NotificationAction) => {
      setItems((list) => list.filter((n) => n.id !== notification.id));
      try {
        const taskId = notification.task_id;
        if (taskId !== null && action === "done") await completeTask(taskId);
        else if (taskId !== null && action === "snooze") await snoozeTask(taskId, 10);
        else if (taskId !== null && action === "skip") await skipTask(taskId);
        await markNotificationRead(notification.id);
        if (action !== "dismiss") announceTasksChanged();
      } finally {
        void refresh();
      }
    },
    [refresh],
  );

  return { items, act };
}

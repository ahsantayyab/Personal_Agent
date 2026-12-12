import type { ReactNode } from "react";
import { Icon } from "./components/Icon";

export const ROUTE_IDS = ["chat", "today", "tasks", "memory", "settings"] as const;
export type RouteId = (typeof ROUTE_IDS)[number];

export interface RouteInfo {
  id: RouteId;
  label: string;
  icon: ReactNode;
  description: string;
  milestone: string;
}

export const ROUTES: RouteInfo[] = [
  {
    id: "chat",
    label: "Chat",
    icon: <Icon name="chat" />,
    description: "Talk with AURA naturally.",
    milestone: "Milestone 2",
  },
  {
    id: "today",
    label: "Today",
    icon: <Icon name="sun" />,
    description: "Your approved schedule for the day, with reminders and check-ins.",
    milestone: "Milestone 5",
  },
  {
    id: "tasks",
    label: "Tasks",
    icon: <Icon name="check" />,
    description: "Everything you need to do, with priorities and due dates.",
    milestone: "Milestone 4",
  },
  {
    id: "memory",
    label: "Memory",
    icon: <Icon name="brain" />,
    description: "What AURA remembers about you. You can review, edit or delete anything.",
    milestone: "Milestone 3",
  },
  {
    id: "settings",
    label: "Settings",
    icon: <Icon name="gear" />,
    description: "Server status, model, timezone and notification preferences.",
    milestone: "Milestone 1",
  },
];

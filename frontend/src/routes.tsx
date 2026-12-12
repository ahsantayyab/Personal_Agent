import type { ReactNode } from "react";
import { Icon } from "./components/Icon";

export const ROUTE_IDS = ["chat", "calendar", "tasks", "memory", "settings"] as const;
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
    id: "calendar",
    label: "Calendar",
    icon: <Icon name="calendar" />,
    description: "Your week and today's agenda.",
    milestone: "Milestone 4",
  },
  {
    id: "tasks",
    label: "Tasks",
    icon: <Icon name="check" />,
    description: "Everything you need to do, with times and reminders.",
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
    description: "Server status, model, voice and notification preferences.",
    milestone: "Milestone 1",
  },
];

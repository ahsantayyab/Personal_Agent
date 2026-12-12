import { apiGet, apiRequest } from "./client";

export const MEMORY_CATEGORIES = ["personal", "preference", "routine", "project", "people", "other"] as const;
export type MemoryCategory = (typeof MEMORY_CATEGORIES)[number];

export const CATEGORY_LABEL: Record<MemoryCategory, string> = {
  personal: "Personal",
  preference: "Likes & dislikes",
  routine: "Routine",
  project: "Projects",
  people: "People",
  other: "Other",
};

export interface Memory {
  id: number;
  content: string;
  category: MemoryCategory;
  sensitive: boolean;
  source: string;
  created_at: string;
  updated_at: string;
}

export interface MemoryInput {
  content?: string;
  category?: MemoryCategory;
  sensitive?: boolean | null;
}

export function listMemories(params: { q?: string; category?: string } = {}) {
  const query = new URLSearchParams(
    Object.entries(params).filter((entry): entry is [string, string] => Boolean(entry[1])),
  ).toString();
  return apiGet<Memory[]>(`/memories${query ? `?${query}` : ""}`);
}

export const createMemory = (input: MemoryInput) => apiRequest<Memory>("POST", "/memories", input);
export const updateMemory = (id: number, input: MemoryInput) =>
  apiRequest<Memory>("PATCH", `/memories/${id}`, input);
export const deleteMemory = (id: number) => apiRequest<void>("DELETE", `/memories/${id}`);
export const MEMORY_EXPORT_URL = "/api/memories/export";

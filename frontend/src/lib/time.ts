/** Date helpers. The API speaks UTC ISO strings; the UI shows the browser's local time. */

export function startOfDay(date: Date): Date {
  const copy = new Date(date);
  copy.setHours(0, 0, 0, 0);
  return copy;
}

export function addDays(date: Date, days: number): Date {
  const copy = new Date(date);
  copy.setDate(copy.getDate() + days);
  return copy;
}

export const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();

export function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  const today = new Date();
  const label = sameDay(date, today)
    ? "Today"
    : sameDay(date, addDays(today, 1))
      ? "Tomorrow"
      : date.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" });
  return `${label}, ${formatTime(iso)}`;
}

/** ISO (UTC) -> value for <input type="datetime-local"> in local time. */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

/** <input type="datetime-local"> value -> ISO (UTC). */
export function fromLocalInput(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
}

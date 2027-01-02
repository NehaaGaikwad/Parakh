export const SLOTS = [
  ["early_morning", "Early morning", "07:00"], ["breakfast", "Breakfast", "08:30"], ["mid_morning", "Mid-morning snack", "11:00"], ["lunch", "Lunch", "13:30"],
  ["evening_snack", "Evening snack", "17:00"], ["dinner", "Dinner", "20:30"], ["bedtime", "Bedtime", "22:00"],
] as const;

/** The date on this device, not the UTC date. */
export const localDay = (date = new Date()) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
export const addDays = (day: string, count: number) => {
  const [year, month, date] = day.split("-").map(Number);
  return localDay(new Date(year, month - 1, date + count));
};
export const dayLabel = (day: string) => {
  const [year, month, date] = day.split("-").map(Number);
  return new Date(year, month - 1, date).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
};
/** Completed out of the meals marked either way; null when nothing has been marked yet. */
export const adherence = (count: { completed: number; skipped: number }) => {
  const marked = count.completed + count.skipped;
  return marked ? Math.round((count.completed / marked) * 100) : null;
};
export const nextMeal = <T extends { time: string; status: string }>(meals: T[], now: string) =>
  meals.find((meal) => meal.status === "planned" && meal.time >= now) ?? null;
/** Whether a meal's date and time have arrived on this device. */
export const isDue = (day: string, time: string, now = new Date()) => `${day}T${time}` <= `${localDay(now)}T${now.toTimeString().slice(0, 5)}`;
export const words = (text: string) => text.split(",").map((word) => word.trim()).filter(Boolean);
export const keyBytes = (base64: string) => {
  const raw = atob(base64.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (base64.length % 4)) % 4));
  return Uint8Array.from(raw, (char) => char.charCodeAt(0));
};

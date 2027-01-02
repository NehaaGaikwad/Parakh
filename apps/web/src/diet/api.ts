import { api } from "../api/client";
import type { Evidence, Meal, Plan, PlanItem, Profile, ProfileResponse, Progress, Reminder, ReminderSettings } from "./types";

const send = <T>(path: string, method = "GET", body?: unknown) => api.request<T>(`/diet${path}`, { method, body: body === undefined ? undefined : JSON.stringify(body) });

export const diet = {
  profile: () => send<ProfileResponse>("/profile"),
  saveProfile: (profile: Profile) => send<ProfileResponse>("/profile", "PUT", profile),
  erase: () => send<void>("/profile", "DELETE"),
  plan: (start: string, days: number) => send<Plan>(`/plan?start=${start}&days=${days}`),
  generate: (start: string, days: 1 | 7, replace = false) => send<Plan>("/plan", "POST", { start, days, replace }),
  updateMeal: (id: string, change: { status?: Meal["status"]; time?: string }) => send<Meal>(`/meals/${id}`, "PUT", change),
  addMeal: (meal: { day: string; slot: string; time: string; title: string }) => send<Meal>("/meals", "POST", meal),
  alternatives: (id: string, item: number, have: string, skip: string[]) =>
    send<{ options: PlanItem[] }>(`/meals/${id}/alternatives?item=${item}&have=${encodeURIComponent(have)}&skip=${skip.slice(-30).join(",")}`),
  replace: (id: string, item: number, foodId: string) => send<Meal>(`/meals/${id}/items/${item}`, "PUT", { food_id: foodId }),
  progress: (today: string, days: number) => send<Progress>(`/progress?today=${today}&days=${days}`),
  reminders: () => send<{ items: Reminder[] }>("/reminders"),
  snooze: (id: string, minutes: number) => send<void>(`/reminders/${id}/snooze`, "POST", { minutes }),
  dismiss: (id: string) => send<void>(`/reminders/${id}/dismiss`, "POST"),
  settings: () => send<ReminderSettings>("/reminder-settings"),
  saveSettings: (settings: ReminderSettings) => send<ReminderSettings>("/reminder-settings", "PUT", settings),
  pushKey: () => send<{ public_key: string | null }>("/push/key"),
  subscribe: (subscription: PushSubscriptionJSON) => send<void>("/push/subscribe", "POST", { endpoint: subscription.endpoint, keys: subscription.keys }),
  unsubscribe: (endpoint: string) => send<void>("/push/unsubscribe", "POST", { endpoint }),
  evidence: () => send<Evidence>("/evidence"),
};

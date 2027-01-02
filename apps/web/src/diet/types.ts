export type Nutrients = Record<string, number>;
export type PlanItem = {
  food_id: string; portion: number; name: string; measure?: string | null; has_page?: boolean; notes?: string[]; serving_g?: number | null; ingredients: { name: string; grams: number }[]; nutrients: Nutrients;
  prep_minutes?: number | null; method?: string; allergens?: string; image?: string | null; image_credit?: { author: string; license: string; source: string } | null;
};
export type Totals = { values: Nutrients; partial: string[] };
export type Meal = { id: string; day: string; slot: string; slot_name: string; time: string; status: "planned" | "completed" | "skipped"; substituted: boolean; title: string | null; items: PlanItem[]; nutrition: Totals | null };
export type Plan = { days: { day: string; meals: Meal[]; nutrition: Totals }[]; review_notice: string; estimate_note: string; notes: string[] };
export type Profile = {
  age: number; sex: string; height_cm: number; weight_kg: number; activity: string; goal: string; diet: string; allergies: string[]; dislikes: string[];
  favourites: string[]; cuisines: string[]; conditions: string[]; meals: Record<string, string>; wake_time: string | null; sleep_time: string | null;
  exercise_time: string | null; trimester: number; baby_months: number; cooking: string; kitchen: string; max_prep_minutes: number | null; timezone: string; consent: boolean;
};
export type Targets = { energy_kcal: number; protein_g: number; fiber_g: number; limits: Record<string, number>; food_groups: Record<string, number>; bmi: number; basis: string[]; care: { condition: string; source: string; points: string[] }[] };
export type ProfileResponse = { profile: Profile | null; screening: { allowed: boolean; reasons: string[]; notes: string[]; bmi: number } | null; targets: Targets | null; review_notice: string };
export type Reminder = { id: string; kind: string; title: string; body: string; status: "pending" | "sent"; due_at: string };
export type ReminderSettings = {
  meals: { enabled: boolean; disabled_slots: string[] }; preparation: { enabled: boolean; minutes_before: number };
  water: { enabled: boolean; every_minutes: number; start: string; end: string }; overview: { enabled: boolean; time: string };
  weekly: { enabled: boolean; day: number; time: string; grocery: boolean }; quiet: { enabled: boolean; start: string; end: string }; paused_until: string | null;
};
type Count = { planned: number; completed: number; skipped: number; substituted: number };
export type Progress = { days: ({ day: string } & Count)[]; total: Count; slots: Record<string, Count>; hardest: string | null; reminders: { snoozed: number; dismissed: number } };
export type Evidence = { sources: Record<string, { title: string; organisation: string; url: string; used_for: string }> };

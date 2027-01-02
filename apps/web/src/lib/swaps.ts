import type { Swap, SwapRow } from "../api/client";
import { formatNumber } from "./nutrition.ts";

export const BADGE_TEXT: Record<Swap["badge"], string> = {
  better: "Better nutritional fit",
  fit: "Better fit, with a trade-off",
  tradeoffs: "Has trade-offs",
  partial: "Some values missing",
  idea: "Idea, not compared",
};

export const AVOIDABLE = [
  ["milk", "Milk"], ["gluten", "Gluten"], ["soybeans", "Soya"], ["peanuts", "Peanuts"], ["nuts", "Tree nuts"], ["sesame", "Sesame"],
] as const;

/** One table row, the substitute first. A missing value is said to be missing, never shown as zero. */
export const rowText = (row: SwapRow) => {
  const amount = (value: number | null) => (value === null ? "not listed" : `${formatNumber(value)} ${row.unit}`);
  return { label: row.label.charAt(0).toUpperCase() + row.label.slice(1), theirs: amount(row.alternative), yours: amount(row.selected) };
};

export const DIETS = [["", "Any"], ["vegetarian", "Vegetarian"], ["vegan", "Vegan"], ["eggetarian", "Eggs are fine"], ["nonvegetarian", "Non-vegetarian"]] as const;
export const OCCASIONS = [["", "Any time"], ["breakfast", "Breakfast"], ["lunch", "Lunch"], ["dinner", "Dinner"], ["tea", "Tea time"], ["snack", "Snack"], ["dessert", "Dessert"], ["postworkout", "After exercise"], ["ontogo", "On the go"]] as const;
export const prepText = (minutes: number | null) => (minutes === null ? null : minutes === 0 ? "No preparation" : `${minutes} min`);

type Preferences = { diet: string; avoid: string[] };
const KEY = "parakh.food-preferences";
/** Diet and foods to leave out stay on this device, so they need not be set on every product. */
export const loadPreferences = (): Preferences => {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<Preferences>;
    return { diet: typeof saved.diet === "string" ? saved.diet : "", avoid: Array.isArray(saved.avoid) ? saved.avoid : [] };
  } catch { return { diet: "", avoid: [] }; }
};
export const savePreferences = (preferences: Preferences) => {
  try { localStorage.setItem(KEY, JSON.stringify(preferences)); } catch { /* private browsing: keep them for this visit only */ }
};

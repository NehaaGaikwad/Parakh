import type { DiscoveryProduct, NutritionIssue } from "../api/client";

/** "sugars" is total sugars. Added sugars, sodium and salt are separate nutrients. */
export const NUTRIENT_LABELS: Record<string, string> = {
  energy: "Energy", protein: "Protein", carbohydrates: "Carbohydrates", sugars: "Total sugars", added_sugars: "Added sugars",
  fat: "Total fat", saturated_fat: "Saturated fat", trans_fat: "Trans fat", fiber: "Dietary fibre", sodium: "Sodium", salt: "Salt",
};

/** Rows that are shown even when the value is missing, so absence is visible. */
export const ALWAYS_SHOWN = ["energy", "sugars", "added_sugars", "fat", "saturated_fat", "sodium", "salt"];

export const ISSUE_TEXT: Record<NutritionIssue, string> = {
  salt_sodium_conflict: "Salt and sodium in this record disagree",
  implausible_value: "This value is not physically possible",
  exceeds_parent_nutrient: "Larger than the total it belongs to",
  provider_estimate: "Estimated by the provider, not from the label",
};

export const observation = (product: DiscoveryProduct, nutrient: string) =>
  (product.nutrition_observations ?? []).find((item) => item.nutrient_id === nutrient && item.value !== null);

/** The amount in a given quantity, always from the per-100 value so rounding never accumulates. */
export const amountIn = (per100: number, quantity: number) => (per100 * quantity) / 100;

/** Share of the FSSAI daily value, or null when FSSAI sets none for this nutrient. */
export const dailyPercent = (product: DiscoveryProduct, nutrient: string, amount: number) => {
  const reference = product.health?.reference.values[nutrient];
  return reference ? (amount / reference.amount) * 100 : null;
};

export const formatNumber = (value: number) => {
  if (value === 0) return "0";
  if (Math.abs(value) < 0.01) return "<0.01";
  return String(Number(value.toFixed(Math.abs(value) >= 100 ? 0 : 2)));
};

export const formatPercent = (percent: number) => (percent > 0 && percent < 1 ? "<1%" : `${Math.round(percent)}%`);

export type NutritionRow = {
  id: string;
  label: string;
  amount: number | null;
  unit: string;
  percent: number | null;
  origin: "catalogue" | "calculated" | "missing";
  derivation: string | null;
  issues: NutritionIssue[];
  equivalent: string | null;
};

/** One row per nutrient for a quantity in the product's own unit (g or ml). */
export const nutritionRows = (product: DiscoveryProduct, quantity: number): NutritionRow[] => {
  const sodium = observation(product, "sodium");
  const merged = Boolean(sodium && !sodium.issues?.includes("salt_sodium_conflict"));
  return Object.entries(NUTRIENT_LABELS).filter(([id]) => !(merged && id === "salt")).flatMap(([id, label]): NutritionRow[] => {
    const item = observation(product, id);
    if (!item) return ALWAYS_SHOWN.includes(id) ? [{ id, label, amount: null, unit: "", percent: null, origin: "missing" as const, derivation: null, issues: [], equivalent: null }] : [];
    const issues = item.issues ?? [];
    const amount = amountIn(Number(item.value), quantity);
    return [{
      id, label, amount, unit: item.unit ?? "",
      // A disputed or impossible value is shown, but no share of a day is worked out from it.
      percent: issues.length ? null : dailyPercent(product, id, amount),
      origin: item.derivation ? ("calculated" as const) : ("catalogue" as const),
      derivation: item.derivation ?? null,
      issues,
      equivalent: id === "sodium" && merged ? saltEquivalent(product, quantity) : null,
    }];
  });
};

/** The salt that a sodium figure corresponds to, saying whether the record or Parakh supplied it. */
export const saltEquivalent = (product: DiscoveryProduct, quantity: number) => {
  const salt = observation(product, "salt");
  if (!salt) return null;
  const source = salt.derivation ? "calculated by Parakh" : "also in the record";
  return `Equivalent to ${formatNumber(amountIn(Number(salt.value), quantity))} g salt (sodium × 2.5; ${source})`;
};

export type Basis = "per100" | "serving" | "pack" | "custom";

export const basisQuantity = (product: DiscoveryProduct, basis: Basis, custom: string): number | null => {
  if (basis === "per100") return 100;
  if (basis === "serving") return product.serving_amount?.value ?? null;
  if (basis === "pack") return product.pack_amount?.value ?? null;
  const typed = Number(custom);
  return custom.trim() && Number.isFinite(typed) && typed > 0 && typed <= 50000 ? typed : null;
};

/** Servings in a pack, only when both sizes are readable and the serving fits in the pack. */
export const servingsPerPack = (product: DiscoveryProduct) => {
  const serving = product.serving_amount;
  const pack = product.pack_amount;
  return serving && pack && serving.unit === pack.unit && serving.value <= pack.value ? pack.value / serving.value : null;
};

export const formatValue = (product: DiscoveryProduct, nutrient: string) => {
  const item = observation(product, nutrient);
  if (!item) return null;
  return `${formatNumber(Number(item.value))} ${item.unit ?? ""}`.trim() + (item.issues?.length ? " (needs checking)" : "");
};

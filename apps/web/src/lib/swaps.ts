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

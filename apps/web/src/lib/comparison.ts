export type NutritionBasis = "per_100g" | "per_100ml" | "per_serving" | "per_package" | "unknown";

export type ComparableObservation = { nutrient_id: string; value: string | null; unit: string | null; basis: NutritionBasis };

export const canCompareMeasurements = (first?: ComparableObservation, second?: ComparableObservation) =>
  Boolean(first && second && first.value !== null && second.value !== null && first.basis !== "unknown" && second.basis !== "unknown" && first.basis === second.basis && first.unit === second.unit);

export const addSelection = (selected: string[], barcode: string) => {
  if (selected.includes(barcode) || selected.length >= 2) return selected;
  return [...selected, barcode];
};

export const removeSelection = (selected: string[], barcode: string) => selected.filter((entry) => entry !== barcode);

export type NutritionBasis = "per_100g" | "per_100ml" | "per_serving" | "per_package" | "unknown";

export type ComparableObservation = { nutrient_id: string; value: string | null; unit: string | null; basis: NutritionBasis };

export const canCompareMeasurements = (first?: ComparableObservation, second?: ComparableObservation) =>
  !first || !second || first.basis === second.basis;

export const addSelection = (selected: string[], barcode: string) => {
  if (selected.includes(barcode) || selected.length >= 2) return selected;
  return [...selected, barcode];
};

export const removeSelection = (selected: string[], barcode: string) => selected.filter((entry) => entry !== barcode);

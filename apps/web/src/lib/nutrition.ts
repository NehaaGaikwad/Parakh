import type { DiscoveryProduct } from "../api/client";

export const NUTRIENT_LABELS: Record<string, string> = {
  energy: "Energy", protein: "Protein", carbohydrates: "Carbohydrates", sugars: "Total sugars", added_sugars: "Added sugars",
  fat: "Total fat", saturated_fat: "Saturated fat", trans_fat: "Trans fat", fiber: "Dietary fibre", sodium: "Sodium", salt: "Salt",
};

export const observation = (product: DiscoveryProduct, nutrient: string) =>
  (product.nutrition_observations ?? []).find((item) => item.nutrient_id === nutrient && item.value !== null);

export const formatValue = (product: DiscoveryProduct, nutrient: string) => {
  const item = observation(product, nutrient);
  if (!item) return null;
  return `${Number(Number(item.value).toFixed(2))} ${item.unit ?? ""}`.trim();
};

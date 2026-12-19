import type { DiscoveryProduct } from "../api/client";

export const persistedProduct = (product: DiscoveryProduct): DiscoveryProduct => ({
  ...product,
  ingredients: Array.isArray(product.ingredients) ? product.ingredients : [],
  allergens: Array.isArray(product.allergens) ? product.allergens : [],
  image_url: product.image_url?.startsWith("blob:") ? null : product.image_url ?? null,
});

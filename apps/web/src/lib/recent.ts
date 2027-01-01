import { api, type DiscoveryProduct } from "../api/client";
import { persistedProduct } from "./productPersistence";
import { kindForKey, recordMark, scopedKey } from "./productMarks";

export const SAVED = "parakh-saved-products";
export const HISTORY = "parakh-scan-history";

export const getLocal = (key: string): DiscoveryProduct[] => {
  try {
    return (JSON.parse(localStorage.getItem(scopedKey(key)) ?? "[]") as DiscoveryProduct[]).map((product) =>
      persistedProduct({ ...product, nutrition: product.nutrition && !Array.isArray(product.nutrition) ? product.nutrition : null }));
  } catch { return []; }
};

const write = (key: string, products: DiscoveryProduct[]) => localStorage.setItem(scopedKey(key), JSON.stringify(products.slice(0, 30)));

export const saveLocal = (key: string, product: DiscoveryProduct) => {
  write(key, [product, ...getLocal(key).filter((entry) => entry.barcode !== product.barcode)]);
  recordMark(key, product);
};

export const removeLocal = (key: string, barcode: string) => {
  write(key, getLocal(key).filter((entry) => entry.barcode !== barcode));
  const kind = kindForKey(key);
  // Signed-out lists live only in this browser, so a failed server call is expected and harmless.
  if (kind && scopedKey(key) !== key) void api.removeProduct(kind, barcode).catch(() => undefined);
};

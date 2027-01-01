import type { DiscoveryProduct } from "../api/client";

/** A stored copy may predate the current health rules, so its badges are not trusted. */
export const withoutHealth = (product: DiscoveryProduct): DiscoveryProduct => ({ ...product, health: undefined });

/** Re-reads saved entries from the catalogue. Anything that cannot be re-read keeps its details but shows no badges. */
export const refreshProducts = (stored: DiscoveryProduct[], find: (barcode: string) => Promise<DiscoveryProduct>, limit = 30) =>
  Promise.all(stored.map((item, index) => (item.barcode && index < limit ? find(item.barcode).catch(() => withoutHealth(item)) : withoutHealth(item))));

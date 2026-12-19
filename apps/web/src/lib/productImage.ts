import type { DiscoveryProduct } from "../api/client";

export const productImageUrl = (product: DiscoveryProduct) => /^https?:\/\//i.test(product.image_url ?? "") ? product.image_url! : null;

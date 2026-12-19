import { useState } from "react";
import type { DiscoveryProduct } from "../api/client";
import { productImageUrl } from "../lib/productImage";

const PLACEHOLDER = "/assets/branding/product-placeholder.svg";

export function ProductImage({ product, className = "", alt }: { product: DiscoveryProduct; className?: string; alt?: string }) {
  const [failed, setFailed] = useState(false);
  const url = failed ? null : productImageUrl(product);
  return <img className={className} src={url ?? PLACEHOLDER} onError={() => setFailed(true)} loading="lazy" alt={alt ?? (url ? `${product.name} packaging` : "Product image unavailable")} data-image-source={url ? "provider" : "placeholder"} />;
}

import { useEffect, useState } from "react";
import type { DiscoveryProduct } from "../api/client";
import { productImageUrl } from "../lib/productImage";

const PLACEHOLDER = "/assets/branding/product-placeholder.svg";

/** Shows the provider photo; falls back from thumbnail to full size, then to a clearly labelled placeholder. */
export function ProductImage({ product, thumb = false, className = "" }: { product: DiscoveryProduct; thumb?: boolean; className?: string }) {
  const full = productImageUrl(product);
  const sources = [thumb && /^https?:\/\//i.test(product.thumbnail_url ?? "") ? product.thumbnail_url : null, full].filter(Boolean) as string[];
  const [attempt, setAttempt] = useState(0);
  useEffect(() => setAttempt(0), [product.barcode]);
  const url = sources[attempt];
  if (!url) return <span className={`no-photo ${className}`} role="img" aria-label={`No photo available for ${product.name}`}><img src={PLACEHOLDER} alt="" /><small>Photo not available</small></span>;
  return <img className={className} src={url} onError={() => setAttempt((value) => value + 1)} loading="lazy" decoding="async" alt={`${product.name} packaging`} />;
}

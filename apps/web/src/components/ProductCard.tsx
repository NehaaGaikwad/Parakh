import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { DiscoveryProduct } from "../api/client";
import { formatValue } from "../lib/nutrition";
import { HealthFlags } from "./HealthWatch";
import { ProductImage } from "./ProductImage";

export function ProductCard({ product, action }: { product: DiscoveryProduct; action?: ReactNode }) {
  const energy = formatValue(product, "energy");
  return (
    <article className="card">
      <Link to={`/products/${product.barcode}`}>
        <div className="card-photo"><ProductImage product={product} thumb /></div>
        <div className="card-body">
          <span className="card-brand">{product.brand ?? "Brand not listed"}</span>
          <h3>{product.name}</h3>
          <HealthFlags product={product} />
          <span className="card-meta">{[product.quantity, energy && `${energy} / 100 g`].filter(Boolean).join(" · ") || product.source_category || "View details"}</span>
        </div>
      </Link>
      {action}
    </article>
  );
}

export const ProductGrid = ({ children }: { children: ReactNode }) => <div className="product-grid">{children}</div>;

export const CardSkeletons = ({ count = 8 }: { count?: number }) => (
  <ProductGrid>{Array.from({ length: count }, (_, index) => <div className="card skeleton" key={index}><div className="card-photo" /><div className="card-body"><i /><i /></div></div>)}</ProductGrid>
);

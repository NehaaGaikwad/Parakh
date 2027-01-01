import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { DiscoveryProduct } from "../api/client";
import { per100 } from "../lib/explore";
import { formatValue } from "../lib/nutrition";
import { HealthFlags } from "./HealthWatch";
import { ProductImage } from "./ProductImage";

export function ProductCard({ product, action, showBarcode = false }: { product: DiscoveryProduct; action?: ReactNode; showBarcode?: boolean }) {
  const energy = formatValue(product, "energy");
  return (
    <article className="card">
      <Link to={`/products/${product.barcode}`}>
        <div className="card-photo"><ProductImage product={product} thumb /></div>
        <div className="card-body">
          <span className="card-brand" title={product.brand ?? undefined}>{product.brand ?? "Brand not listed"}</span>
          <h3>{product.name}</h3>
          <span className="card-meta">{product.quantity || "Pack size not listed"}</span>
          {showBarcode && <span className="card-meta">Barcode {product.barcode}</span>}
          <HealthFlags product={product} />
          <span className="card-meta card-energy">{energy ? `${energy} per ${per100(product)}` : "Energy not listed"}</span>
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

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { ProductCard, ProductGrid } from "../components/ProductCard";
import { api } from "../api/client";
import { refreshProducts, withoutHealth } from "../lib/freshProducts";
import { loadMarks } from "../lib/productMarks";
import { getLocal, HISTORY, removeLocal, SAVED } from "../lib/recent";

export function CollectionPage({ kind }: { kind: "saved" | "history" }) {
  const auth = useAuth();
  const key = kind === "saved" ? SAVED : HISTORY;
  const [products, setProducts] = useState(() => getLocal(key).map(withoutHealth));

  useEffect(() => {
    let active = true;
    void (async () => {
      const list = (await loadMarks(kind)) ?? getLocal(key);
      if (active) setProducts(list.map(withoutHealth));
      // Stored entries are re-read so that photos and badges are current.
      const refreshed = await refreshProducts(list, (barcode) => api.findProductByBarcode(barcode));
      if (active) setProducts(refreshed);
    })();
    return () => { active = false; };
  }, [kind, key]);

  const remove = (barcode: string) => { removeLocal(key, barcode); setProducts((current) => current.filter((item) => item.barcode !== barcode)); };

  return (
    <>
      <div className="page-head">
        <span className="eyebrow">{auth.state.status === "signedIn" ? "Your account" : "This browser"}</span>
        <h1>{kind === "saved" ? "Saved products" : "Recently viewed"}</h1>
        {auth.state.status === "signedOut" && <p>Stored only in this browser. <Link to="/login">Sign in</Link> to keep them with your account.</p>}
      </div>
      {products.length
        ? <ProductGrid>{products.map((product) => <ProductCard key={product.barcode} product={product} action={<button type="button" className="card-remove" onClick={() => remove(product.barcode ?? "")}>Remove</button>} />)}</ProductGrid>
        : <div className="empty-state tall">Nothing here yet.<Link className="primary-button" to="/products">Explore products</Link></div>}
    </>
  );
}

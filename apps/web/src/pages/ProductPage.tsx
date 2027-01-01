import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type DiscoveryProduct } from "../api/client";
import { HealthWatch } from "../components/HealthWatch";
import { Icon } from "../components/Icon";
import { ProductCard, ProductGrid } from "../components/ProductCard";
import { ProductImage } from "../components/ProductImage";
import { describeAdditive } from "../lib/additives";
import { formatValue, NUTRIENT_LABELS } from "../lib/nutrition";
import { getLocal, HISTORY, removeLocal, SAVED, saveLocal } from "../lib/recent";

const HIGHLIGHTS = ["energy", "protein", "sugars", "fat", "salt"];

function Gallery({ product }: { product: DiscoveryProduct }) {
  const shots = [
    { label: "Front", url: product.image_url },
    { label: "Ingredients", url: product.ingredients_image_url },
    { label: "Nutrition", url: product.nutrition_image_url },
  ].filter((shot): shot is { label: string; url: string } => /^https?:\/\//i.test(shot.url ?? ""));
  const [active, setActive] = useState(0);
  const shot = shots[active];
  return (
    <div className="gallery">
      <div className="gallery-main">
        {shot && active > 0 ? <img src={shot.url} alt={`${product.name} — ${shot.label.toLowerCase()} panel`} /> : <ProductImage product={product} />}
      </div>
      {shots.length > 1 && (
        <div className="gallery-thumbs">
          {shots.map((item, index) => <button type="button" key={item.label} className={index === active ? "active" : ""} onClick={() => setActive(index)}><img src={item.url} alt="" /><span>{item.label}</span></button>)}
        </div>
      )}
      {shot && <a className="zoom" href={shot.url} target="_blank" rel="noreferrer">Open full-size photo</a>}
    </div>
  );
}

function ProductView({ product }: { product: DiscoveryProduct }) {
  const [saved, setSaved] = useState(() => getLocal(SAVED).some((item) => item.barcode === product.barcode));
  const [related, setRelated] = useState<DiscoveryProduct[]>([]);
  useEffect(() => {
    if (!product.aisle) return;
    api.browseProducts({ aisle: product.aisle, pageSize: 5 }).then((found) => setRelated(found.results.filter((item) => item.barcode !== product.barcode).slice(0, 4))).catch(() => undefined);
  }, [product]);

  const toggleSaved = () => {
    if (saved) removeLocal(SAVED, product.barcode ?? ""); else saveLocal(SAVED, product);
    setSaved(!saved);
  };
  const rows = Object.keys(NUTRIENT_LABELS).filter((key) => formatValue(product, key));
  const highlights = HIGHLIGHTS.filter((key) => formatValue(product, key));

  return (
    <>
      <nav className="crumbs"><Link to="/products">Products</Link>{product.aisle && <><span>/</span><Link to={`/products?aisle=${product.aisle}`}>{product.source_category ?? "This aisle"}</Link></>}</nav>
      <div className="product-layout">
        <Gallery product={product} />
        <div className="product-info">
          <span className="eyebrow">{product.brand ?? "Brand not listed"}</span>
          <h1>{product.name}</h1>
          <p className="product-subtitle">{[product.quantity, product.source_category].filter(Boolean).join(" · ")}</p>
          <div className="actions">
            <button type="button" className="primary-button" aria-pressed={saved} onClick={toggleSaved}><Icon name={saved ? "check" : "bookmark"} /> {saved ? "Saved" : "Save product"}</button>
            <Link className="ghost-button" to={`/compare?ids=${product.barcode}`}><Icon name="compare" /> Compare</Link>
          </div>
          {highlights.length > 0 && <><div className="highlights">{highlights.map((key) => <div key={key}><b>{formatValue(product, key)}</b><small>{NUTRIENT_LABELS[key]}</small></div>)}</div><p className="fineprint">Per 100 g or 100 ml, as supplied by the catalogue.</p></>}
          <div className="allergens">
            <h2>Allergens listed</h2>
            {product.allergens?.length ? <div className="tags warn">{product.allergens.map((item) => <span key={item}>{item}</span>)}</div> : <p>None listed in this record. That does not mean the product is allergen-free — check the pack.</p>}
          </div>
        </div>
      </div>

      <HealthWatch product={product} />

      <div className="panels">
        <section className="panel">
          <h2>Nutrition</h2>
          {rows.length ? <table><thead><tr><th>Nutrient</th><th>Per 100 g / ml</th></tr></thead><tbody>{rows.map((key) => <tr key={key}><th scope="row">{NUTRIENT_LABELS[key]}</th><td>{formatValue(product, key)}</td></tr>)}</tbody></table> : <p>Nutrition values have not been supplied for this product.</p>}
          {product.serving_size && <p className="fineprint">Declared serving size: {product.serving_size}</p>}
        </section>
        <section className="panel">
          <h2>Ingredients</h2>
          <p className="ingredient-text">{product.ingredients.length ? product.ingredients.join(", ") : "The ingredient list has not been supplied for this product."}</p>
          {product.additives && product.additives.length > 0 && (
            <>
              <h3>Additives identified</h3>
              <ul className="additive-list">{product.additives.map((code) => { const item = describeAdditive(code); return <li key={code}><b>{item.code}</b><span>{item.name ?? "Name not in our list"}{item.role && <small>{item.role}</small>}</span></li>; })}</ul>
              <p className="fineprint">Identifying an additive says nothing by itself about safety for any individual.</p>
            </>
          )}
        </section>
      </div>

      <p className="source-note">Barcode {product.barcode} · Source: <a href={product.source.locator} target="_blank" rel="noreferrer">Open Food Facts</a> · Retrieved {new Date(product.source.retrieved_at).toLocaleDateString("en-IN")} · Community data, not checked by Parakh against the pack.</p>

      {related.length > 0 && <section className="block"><div className="block-head"><h2>More in this aisle</h2></div><ProductGrid>{related.map((item) => <ProductCard key={item.barcode} product={item} />)}</ProductGrid></section>}
    </>
  );
}

export function ProductPage() {
  const { barcode = "" } = useParams();
  const [product, setProduct] = useState<DiscoveryProduct | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setProduct(null); setError("");
    api.findProductByBarcode(barcode).then((found) => { if (!active) return; setProduct(found); saveLocal(HISTORY, found); }).catch((reason: Error) => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, [barcode]);
  if (error) return <div className="empty-state tall"><h1>Product unavailable</h1><p>{error}</p><div className="actions"><Link className="primary-button" to="/products">Search the catalogue</Link><Link className="ghost-button" to="/scan">Scan the label</Link></div></div>;
  if (!product) return <div className="empty-state tall" role="status">Loading product…</div>;
  return <ProductView key={product.barcode} product={product} />;
}

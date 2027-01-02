import { per100 } from "../lib/explore";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type DiscoveryProduct } from "../api/client";
import { HealthWatch } from "../components/HealthWatch";
import { NutritionPanel } from "../components/NutritionPanel";
import { Icon } from "../components/Icon";
import { ProductCard, ProductGrid } from "../components/ProductCard";
import { ProductImage } from "../components/ProductImage";
import { SmartSwaps } from "../components/SmartSwaps";
import { describeAdditive } from "../lib/additives";
import { formatValue, NUTRIENT_LABELS, observation } from "../lib/nutrition";
import { getLocal, HISTORY, removeLocal, SAVED, saveLocal } from "../lib/recent";

const HIGHLIGHTS = ["energy", "sugars", "added_sugars", "sodium"];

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
  const highlights = HIGHLIGHTS.filter((key) => formatValue(product, key));

  return (
    <>
      <nav className="crumbs"><Link to="/products">Products</Link>{product.aisle && <><span>/</span><Link to={`/products?aisle=${product.aisle}`}>{product.source_category ?? "This aisle"}</Link></>}</nav>
      <nav className="section-nav" aria-label="On this page">
        {[["overview", "Overview"], ["nutrition", "Nutrition"], ["watch", "What to watch"], ["ingredients", "Ingredients"], ["swaps", "Better choices"]].map(([id, label]) => (
          <button type="button" key={id} onClick={() => document.getElementById(id)?.scrollIntoView({ behavior: "smooth" })}>{label}</button>
        ))}
      </nav>
      <div className="product-layout" id="overview">
        <Gallery product={product} />
        <div className="product-info">
          <span className="eyebrow">{product.brand ?? "Brand not listed"}</span>
          <h1>{product.name}</h1>
          <p className="product-subtitle">{[product.quantity, product.source_category].filter(Boolean).join(" · ")}</p>
          <p className={`verify ${product.label_check?.differences.length ? "warn" : ""}`}>{product.label_check ? (product.label_check.differences.length ? "Compared with the pack photo: differences found" : "Compared with the pack photo") : "Community record · not verified against a pack"}{product.barcode_valid === false && " · barcode fails its check digit"}</p>
          <div className="actions">
            <button type="button" className="primary-button" aria-pressed={saved} onClick={toggleSaved}><Icon name={saved ? "check" : "bookmark"} /> {saved ? "Saved" : "Save product"}</button>
            <Link className="ghost-button" to={`/compare?ids=${product.barcode}`}><Icon name="compare" /> Compare</Link>
            <a className="ghost-button" href="#swaps">Better food choices</a>
          </div>
          {highlights.length > 0 && <><div className="highlights">{highlights.map((key) => <div key={key}><b>{formatValue(product, key)}</b><small>{NUTRIENT_LABELS[key]}</small>{key === "sodium" && observation(product, "salt") && <small>= {formatValue(product, "salt")} salt</small>}</div>)}</div><p className="fineprint">Per {per100(product)}, from Open Food Facts; see the table below for sources and calculated values.</p></>}
          <div className="allergens">
            <h2>Allergens listed</h2>
            {product.label_check?.allergen_warning && <div className="notice" role="alert"><b>{product.label_check.allergen_warning}</b> The catalogue record does not list these.</div>}
            {product.allergens?.length ? <div className="tags warn">{product.allergens.map((item) => <span key={item}>{item}</span>)}</div> : <p>None listed in this record. That does not mean the product is allergen-free — check the pack.</p>}
          </div>
        </div>
      </div>

      <div id="nutrition"><NutritionPanel product={product} /></div>

      {product.label_check && (
        <section className="block panel label-check">
          <h2>Pack photo check</h2>
          {product.label_check.differences.length > 0 && <><h3>Where the record and the pack differ</h3><ul>{product.label_check.differences.map((text) => <li key={text}>{text}</li>)}</ul></>}
          <h3>What matched</h3><ul>{product.label_check.confirmed.map((text) => <li key={text}>{text}</li>)}</ul>
          <p className="fineprint">{product.label_check.method} Pack dated {product.label_check.pack_dated}; checked {product.label_check.checked_on}. Recipes change. <a href={product.label_check.photo_url} target="_blank" rel="noreferrer">Open the photo</a></p>
        </section>
      )}

      <div id="watch"><HealthWatch product={product} /></div>

      <div className="panels single" id="ingredients">
        <section className="panel">
          <h2>Ingredients</h2>
          <p className="ingredient-text">{product.ingredients.length ? product.ingredients.join(", ") : "The ingredient list has not been supplied for this product."}</p>
          {product.additives && product.additives.length > 0 && (
            <>
              <h3>Additives identified</h3>
              <ul className="additive-list">{product.additives.map((code) => { const item = describeAdditive(code); return <li key={code}><b>{item.code}</b><span>{item.name}{item.role && <small>{item.role}</small>}</span></li>; })}</ul>
              <p className="fineprint">Identified by Open Food Facts from the ingredient text; names and typical roles are from Parakh’s list and the Open Food Facts additive register. A class and its sub-type are shown once. This says nothing by itself about safety.</p>
            </>
          )}
        </section>
      </div>

      <SmartSwaps product={product} />

      <p className="source-note">Barcode {product.barcode} · Source: <a href={product.source.locator} target="_blank" rel="noreferrer">Open Food Facts</a> · Retrieved {new Date(product.source.retrieved_at).toLocaleDateString("en-IN")} · Community data, not checked by Parakh against the pack.{product.image_url && <> Photos by <a href={product.source.locator} target="_blank" rel="noreferrer">Open Food Facts contributors</a>, <a href="https://creativecommons.org/licenses/by-sa/3.0/" target="_blank" rel="noreferrer">CC BY-SA 3.0</a>.</>}</p>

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

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type AisleList } from "../api/client";
import { AisleImage } from "../components/AisleImage";
import { Icon } from "../components/Icon";
import { ProductCard, ProductGrid } from "../components/ProductCard";
import { NewsList } from "../components/News";
import { refreshProducts, withoutHealth } from "../lib/freshProducts";
import { aisleImage } from "../lib/photos";
import { useCountUp } from "../lib/motion";
import { loadMarks } from "../lib/productMarks";
import { getLocal, HISTORY } from "../lib/recent";

function Stat({ value, label }: { value: number; label: string }) {
  const shown = useCountUp(value);
  return <div><dt>{shown.toLocaleString("en-IN")}</dt><dd>{label}</dd></div>;
}

/** The last four products opened, re-read so that their badges follow the current rules. */
function useRecentlyViewed() {
  const [products, setProducts] = useState(() => getLocal(HISTORY).slice(0, 4).map(withoutHealth));
  useEffect(() => {
    let active = true;
    void (async () => {
      const stored = ((await loadMarks("history")) ?? getLocal(HISTORY)).slice(0, 4);
      const fresh = await refreshProducts(stored, (barcode) => api.findProductByBarcode(barcode));
      if (active) setProducts(fresh);
    })();
    return () => { active = false; };
  }, []);
  return products;
}

export function HomePage() {
  const [catalogue, setCatalogue] = useState<AisleList | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const recent = useRecentlyViewed();

  useEffect(() => {
    setFailed(false);
    api.listAisles().then(setCatalogue).catch(() => setFailed(true));
  }, [attempt]);

  const count = (value: number) => value.toLocaleString("en-IN");

  return (
    <>
      <section className="hero">
        <div className="hero-copy">
          <span className="eyebrow">Know your food</span>
          <h1>See what’s really inside the pack</h1>
          <p>Understand ingredients, nutrition, allergens and additives in packaged foods sold in India, find better choices, and plan your meals with reminders.</p>
          <div className="actions">
            <Link className="primary-button" to="/scan"><Icon name="scan" /> Scan a product</Link>
            <Link className="ghost-button" to="/products">Browse the catalogue <Icon name="arrow" size={16} /></Link>
          </div>
          {catalogue ? (
            <dl className="stats">
              <Stat value={catalogue.total} label="products" />
              {catalogue.with_image <= catalogue.total && <Stat value={catalogue.with_image} label="with photos" />}
              <Stat value={catalogue.aisles.length} label="aisles" />
            </dl>
          ) : <p className="stats-status" role="status">{failed ? "Catalogue figures are unavailable." : "Loading catalogue figures…"}</p>}
        </div>
        <div className="stage">
          <img src="/assets/food/hero-food.webp" alt="" />
          <Link className="float f1" to="/methodology"><Icon name="check" size={15} /> Sources shown for every record</Link>
          <Link className="float f2" to="/scan"><Icon name="scan" size={15} /> Scan the barcode</Link>
          <Link className="float f3" to="/compare"><Icon name="compare" size={15} /> Compare side by side</Link>
        </div>
      </section>

      {failed && <div className="notice" role="alert">The catalogue could not be loaded. Check your connection, then <button type="button" className="link-button" onClick={() => setAttempt((value) => value + 1)}>try again</button>.</div>}

      <section className="block" aria-labelledby="aisles-title">
        <div className="block-head"><h2 id="aisles-title">Shop by aisle</h2><Link to="/products">View everything <Icon name="arrow" size={15} /></Link></div>
        <div className="aisle-grid">
          {!catalogue && !failed && Array.from({ length: 7 }, (_, index) => <div className="aisle-skeleton" key={index} aria-hidden="true" />)}
          {catalogue?.aisles.map((aisle) => (
            <Link key={aisle.slug} to={`/products?aisle=${aisle.slug}`}>
              <AisleImage src={aisleImage(aisle.slug) ?? aisle.image_url} />
              <b>{aisle.label}</b><small>{count(aisle.count)} products</small>
            </Link>
          ))}
          {catalogue && <Link className="aisle-all" to="/products"><b>All products</b><small>{count(catalogue.total)} in the catalogue</small><Icon name="arrow" /></Link>}
        </div>
        {catalogue && catalogue.uncategorised > 0 && (
          <p className="aisle-note">The aisles hold {count(catalogue.total - catalogue.uncategorised)} products. Another {count(catalogue.uncategorised)} are not yet sorted into an aisle. <Link to="/products?aisle=other">Browse unsorted products</Link></p>
        )}
      </section>

      <section className="block" aria-labelledby="news-title">
        <div className="block-head"><h2 id="news-title">Food, health &amp; science updates</h2><Link to="/insights">All insights <Icon name="arrow" size={15} /></Link></div>
        <NewsList limit={4} />
      </section>

      <section className="block steps" aria-label="How Parakh works">
        <div><span>1</span><h3>Find it</h3><p>Search by name or brand, browse by aisle, scan the barcode, or upload a label photo.</p></div>
        <div><span>2</span><h3>Read it clearly</h3><p>See nutrition, ingredients, allergens and additives, what to watch, and where each record came from.</p></div>
        <div><span>3</span><h3>Choose and plan</h3><p>See better alternatives, compare and save products, or build a meal plan with reminders and progress. Parakh gives no made-up health score.</p></div>
      </section>

      {recent.length > 0 && (
        <section className="block" aria-labelledby="recent-title">
          <div className="block-head"><h2 id="recent-title">Recently viewed</h2><Link to="/history">Full history <Icon name="arrow" size={15} /></Link></div>
          <ProductGrid>{recent.map((product) => <ProductCard key={product.barcode} product={product} />)}</ProductGrid>
        </section>
      )}
    </>
  );
}

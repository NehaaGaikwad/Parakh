import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type AisleList, type DiscoveryProduct } from "../api/client";
import { Icon } from "../components/Icon";
import { CardSkeletons, ProductCard, ProductGrid } from "../components/ProductCard";
import { NewsList } from "../components/News";
import { hasPhoto, photo } from "../lib/photos";
import { useCountUp } from "../lib/motion";
import { getLocal, HISTORY } from "../lib/recent";

function Stat({ value, label }: { value: number; label: string }) {
  const shown = useCountUp(value);
  return <div><dt>{shown.toLocaleString("en-IN")}</dt><dd>{label}</dd></div>;
}

export function HomePage() {
  const [catalogue, setCatalogue] = useState<AisleList | null>(null);
  const [popular, setPopular] = useState<DiscoveryProduct[] | null>(null);
  const [failed, setFailed] = useState(false);
  const recent = getLocal(HISTORY).slice(0, 4);

  useEffect(() => {
    api.listAisles().then(setCatalogue).catch(() => setFailed(true));
    api.browseProducts({ pageSize: 48 }).then((found) => {
      // Several pack sizes of one product are separate records; show each product once here.
      const unique = new Map(found.results.map((item) => [`${item.brand} ${item.name}`.toLowerCase(), item]));
      setPopular([...unique.values()].slice(0, 10));
    }).catch(() => setFailed(true));
  }, []);

  return (
    <>
      <section className="hero">
        <div className="hero-copy">
          <span className="eyebrow">Know your food</span>
          <h1>See what’s really inside the pack</h1>
          <p>Ingredients, nutrition, allergens and additives for packaged food sold in India — with the source shown every time.</p>
          <div className="actions">
            <Link className="primary-button" to="/scan"><Icon name="scan" /> Scan a product</Link>
            <Link className="ghost-button" to="/products">Browse the catalogue <Icon name="arrow" size={16} /></Link>
          </div>
          {catalogue && <dl className="stats"><Stat value={catalogue.total} label="products" /><Stat value={catalogue.with_image} label="with photos" /><Stat value={catalogue.aisles.length} label="aisles" /></dl>}
        </div>
        <div className="stage" aria-hidden="true">
          <img src="/assets/food/hero-food.webp" alt="" />
          <span className="float f1"><Icon name="check" size={15} /> Allergens listed</span>
          <span className="float f2"><Icon name="scan" size={15} /> Scan the barcode</span>
          <span className="float f3"><Icon name="compare" size={15} /> Compare side by side</span>
        </div>
      </section>

      {failed && <div className="notice" role="alert">The catalogue could not be loaded. Check that the Parakh API is running, then refresh.</div>}

      <section className="block">
        <div className="block-head"><h2>Shop by aisle</h2><Link to="/products">View everything <Icon name="arrow" size={15} /></Link></div>
        <div className="aisle-grid">
          {catalogue?.aisles.map((aisle) => (
            <Link key={aisle.slug} to={`/products?aisle=${aisle.slug}`}>
              <span className="aisle-photo">{(hasPhoto(aisle.slug) || aisle.image_url) && <img src={hasPhoto(aisle.slug) ? photo(aisle.slug) : aisle.image_url!} alt="" loading="lazy" />}</span>
              <b>{aisle.label}</b><small>{aisle.count.toLocaleString("en-IN")} products</small>
            </Link>
          ))}
          {catalogue && <Link className="aisle-all" to="/products"><b>All products</b><small>{catalogue.total.toLocaleString("en-IN")} in the catalogue</small><Icon name="arrow" /></Link>}
        </div>
      </section>

      <section className="block">
        <div className="block-head"><h2>Popular right now</h2><Link to="/products">See more <Icon name="arrow" size={15} /></Link></div>
        {popular ? <ProductGrid>{popular.map((product) => <ProductCard key={product.barcode} product={product} />)}</ProductGrid> : !failed && <CardSkeletons />}
      </section>

      <section className="block">
        <div className="block-head"><h2>In the news today</h2><Link to="/insights">All insights <Icon name="arrow" size={15} /></Link></div>
        <NewsList limit={4} />
      </section>

      <section className="block steps">
        <div><span>1</span><h3>Find it</h3><p>Search by name or brand, or point your camera at the barcode.</p></div>
        <div><span>2</span><h3>Read it clearly</h3><p>Nutrition per 100 g, the full ingredient list, allergens and additive names in one place.</p></div>
        <div><span>3</span><h3>Choose with context</h3><p>Put two products side by side. Parakh compares like with like and gives no made-up health score.</p></div>
      </section>

      {recent.length > 0 && (
        <section className="block">
          <div className="block-head"><h2>Recently viewed</h2><Link to="/history">Full history <Icon name="arrow" size={15} /></Link></div>
          <ProductGrid>{recent.map((product) => <ProductCard key={product.barcode} product={product} />)}</ProductGrid>
        </section>
      )}
    </>
  );
}

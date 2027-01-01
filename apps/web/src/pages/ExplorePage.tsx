import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, type Aisle, type BrowseResponse, type DiscoveryProduct } from "../api/client";
import { CardSkeletons, ProductCard, ProductGrid } from "../components/ProductCard";

const PAGE_SIZE = 24;

export function ExplorePage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const aisle = params.get("aisle") ?? "";
  const sort = (params.get("sort") as "popular" | "name" | "relevance" | null) ?? (q ? "relevance" : "popular");
  const page = Math.max(1, Number(params.get("page")) || 1);
  const [aisles, setAisles] = useState<Aisle[]>([]);
  const [data, setData] = useState<BrowseResponse | null>(null);
  const [online, setOnline] = useState<DiscoveryProduct[] | "loading" | "failed" | null>(null);
  const [error, setError] = useState("");

  useEffect(() => { api.listAisles().then((found) => setAisles(found.aisles)).catch(() => undefined); }, []);
  useEffect(() => {
    let active = true;
    setData(null); setOnline(null); setError("");
    api.browseProducts({ q, aisle, sort, page, pageSize: PAGE_SIZE }).then((found) => {
      if (!active) return;
      setData(found);
      // Few local matches: widen the search to Open Food Facts' live India listings.
      if (q.length >= 2 && !aisle && page === 1 && found.total < 8) {
        setOnline("loading");
        api.searchProducts(q).then(({ results }) => { if (active) setOnline(results.filter((item) => !found.results.some((local) => local.barcode === item.barcode))); }).catch(() => { if (active) setOnline("failed"); });
      }
    }).catch((reason: Error) => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, [q, aisle, sort, page]);

  const update = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    if (!("page" in changes)) next.delete("page");
    Object.entries(changes).forEach(([key, value]) => (value ? next.set(key, value) : next.delete(key)));
    setParams(next);
    window.scrollTo(0, 0);
  };
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <>
      <div className="page-head">
        <span className="eyebrow">India catalogue</span>
        <h1>{q ? `Results for “${q}”` : aisles.find((item) => item.slug === aisle)?.label ?? "Explore products"}</h1>
      </div>
      <div className="chips" role="group" aria-label="Filter by aisle">
        <button type="button" className={aisle ? "" : "active"} onClick={() => update({ aisle: "" })}>All</button>
        {aisles.map((item) => <button type="button" key={item.slug} className={aisle === item.slug ? "active" : ""} onClick={() => update({ aisle: item.slug })}>{item.label}</button>)}
      </div>
      <div className="toolbar">
        <span role="status">{data ? `${data.total.toLocaleString("en-IN")} products` : "Loading…"}</span>
        <label>Sort <select value={sort} onChange={(event) => update({ sort: event.target.value })}>{q && <option value="relevance">Best match</option>}<option value="popular">Most popular</option><option value="name">Name A–Z</option></select></label>
      </div>
      {error && <div className="notice" role="alert">{error}</div>}
      {!data && !error && <CardSkeletons count={12} />}
      {data && data.results.length > 0 && <ProductGrid>{data.results.map((product) => <ProductCard key={product.barcode} product={product} />)}</ProductGrid>}
      {data && data.total === 0 && online === null && <div className="empty-state">No products match. Try a shorter name, or another aisle.</div>}
      {data && pages > 1 && (
        <nav className="pager" aria-label="Pages">
          <button type="button" disabled={page <= 1} onClick={() => update({ page: String(page - 1) })}>Previous</button>
          <span>Page {page} of {pages}</span>
          <button type="button" disabled={page >= pages} onClick={() => update({ page: String(page + 1) })}>Next</button>
        </nav>
      )}
      {online !== null && (
        <section className="block">
          <div className="block-head"><h2>More from Open Food Facts</h2></div>
          {online === "loading" ? <CardSkeletons count={4} />
            : online === "failed" ? <div className="empty-state">Live search is unavailable right now.</div>
            : online.length ? <ProductGrid>{online.map((product) => <ProductCard key={product.barcode} product={product} />)}</ProductGrid>
            : <div className="empty-state">Nothing else found. If you have the pack, <a href="/scan">scan its label</a>.</div>}
        </section>
      )}
    </>
  );
}

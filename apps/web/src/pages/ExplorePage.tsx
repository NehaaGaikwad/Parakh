import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type AisleList, type BrowseResponse, type DiscoveryProduct } from "../api/client";
import { Icon } from "../components/Icon";
import { CardSkeletons, ProductCard, ProductGrid } from "../components/ProductCard";
import { isNutrientSort, lookAlikes, PAGE_SIZE, pageCount, readPage, readSort, resultRange, SORT_GROUPS } from "../lib/explore";

export function ExplorePage() {
  const [params, setParams] = useSearchParams();
  const q = (params.get("q") ?? "").trim();
  const aisle = params.get("aisle") ?? "";
  const sort = readSort(params.get("sort"), q);
  const basis = (params.get("basis") === "ml" || params.get("basis") === "g" ? params.get("basis") : "") as "" | "g" | "ml";
  const page = readPage(params.get("page"));
  const [catalogue, setCatalogue] = useState<AisleList | null>(null);
  const [data, setData] = useState<BrowseResponse | null>(null);
  const [online, setOnline] = useState<DiscoveryProduct[] | "loading" | "failed" | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [term, setTerm] = useState(q);
  const top = useRef<HTMLDivElement>(null);
  const chips = useRef<HTMLDivElement>(null);

  useEffect(() => setTerm(q), [q]);
  useEffect(() => { api.listAisles().then(setCatalogue).catch(() => undefined); }, [attempt]);
  useEffect(() => {
    let active = true;
    setData(null); setOnline(null); setError("");
    api.browseProducts({ q, aisle, sort, basis, page, pageSize: PAGE_SIZE }).then((found) => {
      if (!active) return;
      setData(found);
      // Few local matches: widen the search to Open Food Facts' live India listings.
      if (q.length >= 2 && !aisle && page === 1 && found.total < 8) {
        setOnline("loading");
        api.searchProducts(q).then(({ results }) => { if (active) setOnline(results.filter((item) => !found.results.some((local) => local.barcode === item.barcode))); }).catch(() => { if (active) setOnline("failed"); });
      }
    }).catch((reason: Error) => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, [q, aisle, sort, basis, page, attempt]);

  // On narrow screens the chips scroll sideways; keep the chosen one in view.
  useEffect(() => {
    const row = chips.current;
    const chosen = row?.querySelector<HTMLElement>(".active");
    if (row && chosen) row.scrollLeft = chosen.offsetLeft - row.offsetLeft - (row.clientWidth - chosen.offsetWidth) / 2;
  }, [aisle, catalogue]);

  const update = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    if (!("page" in changes)) next.delete("page");
    Object.entries(changes).forEach(([key, value]) => (value ? next.set(key, value) : next.delete(key)));
    setParams(next);
  };
  const turn = (to: number) => { update({ page: String(to) }); top.current?.scrollIntoView(); };
  const search = (event: FormEvent) => { event.preventDefault(); update({ q: term.trim(), sort: "" }); };

  const count = (value: number) => value.toLocaleString("en-IN");
  const pages = data ? pageCount(data.total) : 1;
  const beyond = Boolean(data && data.total > 0 && page > pages);
  const counts = data?.aisle_counts ?? {};
  const all = Object.values(counts).reduce((sum, value) => sum + value, 0);
  const filters = [{ slug: "", label: "All" }, ...(catalogue?.aisles ?? []), { slug: "other", label: "Unsorted" }];
  const title = q ? `Results for “${q}”` : aisle === "other" ? "Unsorted products" : catalogue?.aisles.find((item) => item.slug === aisle)?.label ?? "Explore products";
  const same = lookAlikes(data?.results ?? []);

  return (
    <>
      <div className="page-head">
        <span className="eyebrow">India catalogue</span>
        <h1>{title}</h1>
      </div>

      <form className="explore-search" role="search" aria-label="Search this catalogue" onSubmit={search}>
        <Icon name="search" />
        <input value={term} onChange={(event) => setTerm(event.target.value)} placeholder="Search by name, brand or barcode" aria-label="Search the catalogue" maxLength={120} />
        {(term || q) && <button type="button" className="clear" onClick={() => { setTerm(""); update({ q: "", sort: sort === "relevance" ? "" : params.get("sort") ?? "" }); }}>Clear</button>}
        <button type="submit" className="primary-button">Search</button>
      </form>

      <div className="chips aisle-chips" role="group" aria-label="Filter by aisle" ref={chips}>
        {filters.map((item) => {
          const value = data ? (item.slug ? counts[item.slug] ?? 0 : all) : null;
          return (
            <button type="button" key={item.slug || "all"} className={aisle === item.slug ? "active" : ""} aria-pressed={aisle === item.slug} onClick={() => update({ aisle: item.slug, basis: "" })}>
              {item.label}{value !== null && <small>{count(value)}</small>}
            </button>
          );
        })}
      </div>

      <div className="toolbar" ref={top}>
        <span role="status">{data ? resultRange(data.total, Math.min(page, pages)) : error ? "" : "Loading…"}</span>
        <div>
          <label>Sort <select value={sort} onChange={(event) => update({ sort: event.target.value, basis: "" })}>
            {q && <option value="relevance">Best match</option>}
            {SORT_GROUPS.map((group) => <optgroup key={group.label} label={group.label}>{group.options.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</optgroup>)}
          </select></label>
          {isNutrientSort(sort) && <label>Compare <select value={data?.sort_basis ?? basis} onChange={(event) => update({ basis: event.target.value })}>
            <option value="g">per 100 g</option>
            <option value="ml">per 100 ml</option>
          </select></label>}
        </div>
      </div>
      {sort === "popular" && <p className="sort-note">Most popular: Indian barcodes with photos first, ordered by Open Food Facts scan counts.</p>}
      {data && data.ranked !== null && <p className="sort-note">Ranked {count(data.ranked)} of {count(data.total)} by their value per 100 {data.sort_basis}. Products without a usable value on that basis follow, unranked.</p>}

      {error && <div className="notice" role="alert">{error} <button type="button" className="link-button" onClick={() => setAttempt((value) => value + 1)}>Try again</button></div>}
      {!data && !error && <CardSkeletons count={12} />}
      {data && data.results.length > 0 && <ProductGrid>{data.results.map((product) => <ProductCard key={product.barcode} product={product} showBarcode={same.has(product.barcode)} />)}</ProductGrid>}
      {data && data.total === 0 && online !== "loading" && !(Array.isArray(online) && online.length) && <div className="empty-state">No products match. Try a shorter name or another aisle. <Link to="/products">Show all products</Link></div>}
      {beyond && <div className="empty-state">There is no page {page}. <button type="button" className="link-button" onClick={() => turn(pages)}>Go to the last page</button></div>}
      {data && pages > 1 && !beyond && (
        <nav className="pager" aria-label="Pages">
          <button type="button" disabled={page <= 1} onClick={() => turn(page - 1)}>Previous</button>
          <span>Page {page} of {pages}</span>
          <button type="button" disabled={page >= pages} onClick={() => turn(page + 1)}>Next</button>
        </nav>
      )}
      <p className="fineprint explore-note">Badges mark one measured nutrient above a UK label threshold, not Indian law, and are not a health score. Open a product to see the basis of each.</p>
      {online !== null && (
        <section className="block">
          <div className="block-head"><h2>More from Open Food Facts</h2></div>
          {online === "loading" ? <CardSkeletons count={4} />
            : online === "failed" ? <div className="empty-state">Live search is unavailable right now.</div>
            : online.length ? <ProductGrid>{online.map((product) => <ProductCard key={product.barcode} product={product} />)}</ProductGrid>
            : <div className="empty-state">Nothing else found. If you have the pack, <Link to="/scan">scan its label</Link>.</div>}
        </section>
      )}
    </>
  );
}

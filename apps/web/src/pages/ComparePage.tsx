import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type DiscoveryProduct } from "../api/client";
import { Icon } from "../components/Icon";
import { ProductImage } from "../components/ProductImage";
import { addSelection, canCompareMeasurements, removeSelection } from "../lib/comparison";
import { formatValue, NUTRIENT_LABELS, observation } from "../lib/nutrition";

function Picker({ onPick }: { onPick: (barcode: string) => void }) {
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<DiscoveryProduct[]>([]);
  useEffect(() => {
    const term = query.trim();
    if (term.length < 2) { setMatches([]); return; }
    let active = true;
    const timer = window.setTimeout(() => { api.browseProducts({ q: term, sort: "relevance", pageSize: 5 }).then((found) => { if (active) setMatches(found.results); }).catch(() => undefined); }, 220);
    return () => { active = false; window.clearTimeout(timer); };
  }, [query]);
  return (
    <div className="picker">
      <b>Add a product</b>
      <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search name or brand" aria-label="Search a product to compare" />
      {matches.map((item) => <button type="button" key={item.barcode} onClick={() => { setQuery(""); onPick(item.barcode ?? ""); }}><ProductImage product={item} thumb className="search-thumb" /><span><b>{item.name}</b><small>{item.brand}</small></span></button>)}
    </div>
  );
}

export function ComparePage() {
  const [params, setParams] = useSearchParams();
  const ids = (params.get("ids") ?? "").split(",").filter(Boolean).slice(0, 2);
  const key = ids.join(",");
  const [products, setProducts] = useState<Record<string, DiscoveryProduct>>({});
  const [error, setError] = useState("");

  useEffect(() => {
    key.split(",").filter(Boolean).forEach((barcode) => {
      api.findProductByBarcode(barcode).then((found) => setProducts((current) => ({ ...current, [barcode]: found }))).catch((reason: Error) => setError(reason.message));
    });
  }, [key]);

  const select = (next: string[]) => { setError(""); setParams(next.length ? { ids: next.join(",") } : {}); };
  const pair = ids.map((id) => products[id]).filter(Boolean);
  const nutrients = pair.length === 2 ? Object.keys(NUTRIENT_LABELS).filter((nutrient) => !(nutrient === "salt" && pair.every((item) => observation(item, "sodium") && !observation(item, "sodium")?.issues?.length))).filter((nutrient) => observation(pair[0], nutrient) || observation(pair[1], nutrient)) : [];
  const text = (values: string[] | undefined) => (values?.length ? values.join(", ") : "Not supplied");

  return (
    <>
      <div className="page-head"><span className="eyebrow">Side by side</span><h1>Compare two products</h1><p>Only values with the same basis and unit are marked as directly comparable.</p></div>
      {error && <div className="notice" role="alert">{error}</div>}
      <div className="compare-slots">
        {[0, 1].map((slot) => {
          const product = products[ids[slot]];
          if (!ids[slot]) return <div className="slot" key={slot}><Picker onPick={(barcode) => select(addSelection(ids, barcode))} /></div>;
          return (
            <div className="slot" key={slot}>
              <button type="button" className="slot-remove" aria-label="Remove product" onClick={() => select(removeSelection(ids, ids[slot]))}><Icon name="close" /></button>
              {product ? <Link to={`/products/${product.barcode}`}><ProductImage product={product} className="slot-photo" /><small>{product.brand}</small><b>{product.name}</b></Link> : <p role="status">Loading…</p>}
            </div>
          );
        })}
      </div>
      {pair.length === 2 && (
        <div className="panel compare-scroll">
          <table className="compare-table">
            <thead><tr><th>Per 100 g or ml</th><th>{pair[0].name}</th><th>{pair[1].name}</th></tr></thead>
            <tbody>
              {nutrients.map((nutrient) => {
                const left = observation(pair[0], nutrient);
                const right = observation(pair[1], nutrient);
                return <tr key={nutrient}><th scope="row">{NUTRIENT_LABELS[nutrient]}<small>{left?.issues?.length || right?.issues?.length ? "Value needs checking" : canCompareMeasurements(left, right) ? "Directly comparable" : left && right ? "Different basis — do not compare" : "Incomplete data"}</small></th>{pair.map((item) => <td key={item.barcode}>{formatValue(item, nutrient) ?? "Not supplied"}{nutrient === "sodium" && observation(item, "salt") && <small className="muted"> (= {formatValue(item, "salt")} salt)</small>}</td>)}</tr>;
              })}
              <tr><th scope="row">Health watch</th>{pair.map((item) => <td key={item.barcode}>{item.health?.concerns.length ? item.health.concerns.map((concern) => `${concern.level === "high" ? "High: " : ""}${concern.component}`).join(", ") : "Nothing flagged in supplied data"}</td>)}</tr>
              <tr><th scope="row">Allergens</th>{pair.map((item) => <td key={item.barcode}>{text(item.allergens)}</td>)}</tr>
              <tr><th scope="row">Additives</th>{pair.map((item) => <td key={item.barcode}>{text(item.additives)}</td>)}</tr>
              <tr><th scope="row">Ingredients</th>{pair.map((item) => <td key={item.barcode}>{text(item.ingredients)}</td>)}</tr>
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

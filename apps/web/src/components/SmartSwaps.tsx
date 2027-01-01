import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type DiscoveryProduct, type Swap, type SwapResponse } from "../api/client";
import { AVOIDABLE, BADGE_TEXT, rowText } from "../lib/swaps";
import { Icon } from "./Icon";
import { ProductImage } from "./ProductImage";

function SwapCard({ swap, selected }: { swap: Swap; selected: string }) {
  return (
    <article className="swap">
      <div className="swap-photo">
        {swap.kind === "product" ? <ProductImage product={swap.product} thumb />
          : swap.image ? <img className="swap-food" src={swap.image} alt={swap.name} loading="lazy" />
          : <span className="swap-nophoto">{swap.name}</span>}
      </div>
      <div className="swap-body">
        <span className={`swap-outcome ${swap.badge}`}>{BADGE_TEXT[swap.badge]}</span>
        <span className="card-brand">{swap.kind === "product" ? [swap.product.brand, swap.category].filter(Boolean).join(" · ") : swap.category}</span>
        <h3>{swap.name}</h3>
        {swap.kind === "food" && <p className="swap-meta">{swap.also.length > 0 && `Also called ${swap.also.join(", ")}. `}{swap.preparation}</p>}
        <p className="swap-why">{swap.why}</p>
        {swap.advantages.length > 0 && <ul className="swap-reasons">{swap.advantages.map((item) => <li key={item}><Icon name="check" size={14} /> {item}</li>)}</ul>}
        {swap.tradeoffs.length > 0 && (
          <div className="swap-tradeoffs"><b>{swap.tradeoffs.length > 1 ? "Trade-offs" : "Trade-off"}</b><ul>{swap.tradeoffs.map((item) => <li key={item}>{item}</li>)}</ul></div>
        )}
        {swap.portion && <p className="swap-meta">{swap.portion}</p>}
        {swap.comparisons.length > 0 && (
          <details className="swap-table">
            <summary>Compare the numbers</summary>
            <table>
              <thead><tr><th>{swap.basis}</th><th>This one</th><th>Yours</th></tr></thead>
              <tbody>{swap.comparisons.map((row) => { const text = rowText(row); return <tr key={row.nutrient} className={row.verdict}><th scope="row">{text.label}</th><td>{text.theirs}</td><td>{text.yours}</td></tr>; })}</tbody>
            </table>
          </details>
        )}
        {swap.notes.map((note) => <p className="swap-meta" key={note}>{note}</p>)}
        <p className="swap-note">{swap.allergens}</p>
        <p className="fineprint">
          {swap.verification} {swap.source && <a href={swap.source.url} target="_blank" rel="noreferrer">{swap.source.label}</a>}
          {swap.kind === "food" && swap.image_credit && <> · Photo: <a href={swap.image_credit.source} target="_blank" rel="noreferrer">{swap.image_credit.author}, {swap.image_credit.license}</a></>}
        </p>
        {swap.kind === "product" && (
          <div className="actions">
            <Link className="primary-button" to={`/products/${swap.product.barcode}`}>View product</Link>
            <Link className="ghost-button" to={`/compare?ids=${selected},${swap.product.barcode}`}><Icon name="compare" /> Compare</Link>
          </div>
        )}
      </div>
    </article>
  );
}

function SwapGroup({ title, intro, swaps, selected }: { title: string; intro: string; swaps: Swap[]; selected: string }) {
  if (swaps.length === 0) return null;
  return (
    <>
      <h3 className="health-sub">{title}</h3>
      <p className="swap-meta swap-intro">{intro}</p>
      <div className="swap-grid">{swaps.map((swap) => <SwapCard key={swap.id} swap={swap} selected={selected} />)}</div>
    </>
  );
}

export function SmartSwaps({ product }: { product: DiscoveryProduct }) {
  const barcode = product.barcode ?? "";
  const [avoid, setAvoid] = useState<string[]>([]);
  const [result, setResult] = useState<SwapResponse | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setResult(null); setFailed(false);
    api.findSwaps(barcode, avoid).then((found) => { if (active) setResult(found); }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [barcode, avoid, attempt]);
  const toggle = (name: string) => setAvoid((list) => (list.includes(name) ? list.filter((item) => item !== name) : [...list, name]));

  return (
    <section className="block swaps" id="swaps" aria-labelledby="swaps-title">
      <div className="block-head"><h2 id="swaps-title">Better food choices</h2></div>
      <p className="health-intro">Explore practical alternatives that may better suit your nutritional goals.</p>
      <div className="chips swap-avoid" role="group" aria-label="Leave out foods containing">
        <span>Leave out:</span>
        {AVOIDABLE.map(([value, label]) => <button type="button" key={value} className={avoid.includes(value) ? "active" : ""} aria-pressed={avoid.includes(value)} onClick={() => toggle(value)}>{label}</button>)}
      </div>
      {avoid.length > 0 && <p className="swap-note">This filter uses what records declare, which can be incomplete. It is not a safety check: read the pack.</p>}
      {failed && <div className="notice" role="alert">Suggestions could not be loaded. <button type="button" className="link-button" onClick={() => setAttempt((value) => value + 1)}>Try again</button></div>}
      {!result && !failed && <div className="empty-state" role="status">Looking for suitable choices…</div>}
      {result && (
        <>
          {result.concerns.length > 0 && (
            <p className="swap-concerns">In place of {result.role}, we look for: {result.concerns.map((item) => <b key={item.nutrient}>{item.nutrient === "fiber" ? "more fibre" : `less ${item.label}`}</b>)}</p>
          )}
          {result.message && <div className="empty-state">{result.message}</div>}
          <SwapGroup title="Better nutritional fit" intro="Improves what matters here, with no important known trade-off." swaps={result.better} selected={barcode} />
          <SwapGroup title="Alternative options" intro="Better in some ways; check the trade-offs or missing values." swaps={result.options} selected={barcode} />
          <SwapGroup title="Simple homemade choices" intro="Foods and quick meals that need no packet." swaps={result.homemade} selected={barcode} />
          <p className="fineprint">Your product: {result.confidence.text} No food suits everyone, and this is not medical or dietary advice.</p>
        </>
      )}
    </section>
  );
}

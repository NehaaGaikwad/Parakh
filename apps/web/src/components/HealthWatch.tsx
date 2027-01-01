import type { DiscoveryProduct } from "../api/client";

const LEVEL = { high: "High", moderate: "Watch", note: "Note" } as const;

/** Compact flags for product cards: only the "high" concerns. */
export function HealthFlags({ product }: { product: DiscoveryProduct }) {
  const high = product.health?.concerns.filter((item) => item.level === "high") ?? [];
  if (!high.length) return null;
  return <span className="flags">{high.slice(0, 3).map((item) => <i key={item.id}>High {item.component.toLowerCase()}</i>)}</span>;
}

export function HealthWatch({ product }: { product: DiscoveryProduct }) {
  const health = product.health;
  if (!health) return null;
  return (
    <section className="block health">
      <div className="block-head"><h2>What to watch in this product</h2></div>
      <p className="health-intro">Possible health effects of <b>regularly eating too much</b>. The risk depends on how much and how often you eat it and on the rest of your diet; it is not a prediction for you.</p>
      {health.concerns.length === 0 && <div className="empty-state">Nothing crossed our thresholds in the information supplied. That does not mean the product is healthy.</div>}
      <div className="concern-grid">
        {health.concerns.map((item) => (
          <article key={item.id} className={`concern ${item.level}`}>
            <header><h3>{item.component}</h3><span>{LEVEL[item.level]}</span></header>
            <p className="concern-amount">{item.detail}</p>
            {item.daily_percent !== null && (
              <div className="meter">
                <div><i style={{ width: `${Math.min(100, item.daily_percent)}%` }} /></div>
                <small>100 g or ml = {item.daily_percent}% of an adult’s daily reference value</small>
              </div>
            )}
            <p>{item.effect}</p>
            <ul aria-label="Linked conditions">{item.conditions.map((condition) => <li key={condition}>{condition}</li>)}</ul>
            <a href={item.source_url} target="_blank" rel="noreferrer">{item.source_label}</a>
          </article>
        ))}
      </div>
      {health.not_supplied.length > 0 && <div className="notice">Not checked, because this record does not supply it: {health.not_supplied.join(", ")}.</div>}
      <p className="fineprint">Daily reference values: FSSAI (2000 kcal adult diet). “High” and “Watch” bands: <a href={health.threshold_source.url} target="_blank" rel="noreferrer">{health.threshold_source.label}</a>, which are not Indian legal limits. This is not medical advice; children, pregnancy and existing conditions change what is suitable.</p>
    </section>
  );
}

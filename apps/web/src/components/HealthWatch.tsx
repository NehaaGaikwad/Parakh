import type { Concern, DiscoveryProduct } from "../api/client";
import { amountIn, dailyPercent, formatPercent, observation } from "../lib/nutrition";

const LEVEL = { high: "High", moderate: "Medium", note: "Note" } as const;

/** What one declared serving and the whole pack contribute to the FSSAI daily value. */
function Shares({ product, nutrient }: { product: DiscoveryProduct; nutrient: string }) {
  const item = observation(product, nutrient);
  if (!item || item.issues?.length) return null;
  const unit = product.nutrition_unit ?? "g";
  const sizes = [["100 " + unit, 100], ["One serving", product.serving_amount?.value], ["Whole pack", product.pack_amount?.value]] as const;
  return (
    <div className="shares">
      <small>{nutrient === "added_sugars" ? "Added sugars" : "Share"} of an adult’s daily value</small>
      {sizes.map(([label, quantity]) => {
        const percent = quantity ? dailyPercent(product, nutrient, amountIn(Number(item.value), quantity)) : null;
        return percent === null ? null : <div key={label}><span>{label}</span><b>{formatPercent(percent)}</b></div>;
      })}
    </div>
  );
}

/** Compact flags for product cards: only the "high" concerns. */
export function HealthFlags({ product }: { product: DiscoveryProduct }) {
  const high = product.health?.concerns.filter((item) => item.level === "high") ?? [];
  if (!high.length) return null;
  return <span className="flags">{high.slice(0, 3).map((item) => <i key={item.id} title={[item.detail, item.threshold].filter(Boolean).join(". ")}>High {item.component.toLowerCase()}</i>)}</span>;
}

function Card({ item, product }: { item: Concern; product: DiscoveryProduct }) {
  return (
    <article className={`concern ${item.level}`}>
      <header><h3>{item.component}</h3><span>{LEVEL[item.level]}</span></header>
      <p className="concern-amount">{item.detail}</p>
      {item.daily_nutrient && <Shares product={product} nutrient={item.daily_nutrient} />}
      {item.threshold && <p className="fineprint">{item.threshold}</p>}
      <p>{item.effect}</p>
      {item.conditions.length > 0 && <><small className="conditions-label">{item.conditions_label}</small><ul>{item.conditions.map((condition) => <li key={condition}>{condition}</li>)}</ul></>}
      {item.also_linked?.length > 0 && <p className="fineprint">Also associated with (broader evidence): {item.also_linked.join(", ").toLowerCase()}.</p>}
      <a href={item.source_url} target="_blank" rel="noreferrer">{item.source_label}</a>
    </article>
  );
}

export function HealthWatch({ product }: { product: DiscoveryProduct }) {
  const health = product.health;
  if (!health) return null;
  return (
    <section className="block health">
      <div className="block-head"><h2>What to watch in this product</h2></div>
      <p className="health-intro">Measured amounts, and what health bodies say about <b>regularly eating too much</b>. One serving does not determine anyone’s health, and this is not a prediction for you.</p>
      {health.concerns.length === 0 && <div className="empty-state">Nothing crossed our thresholds in the information supplied. That does not mean the product is healthy.</div>}
      <div className="concern-grid">
        {health.concerns.filter((item) => item.kind !== "ingredient").map((item) => <Card key={item.id} item={item} product={product} />)}
      </div>
      {health.concerns.some((item) => item.kind === "ingredient") && (
        <>
          <h3 className="health-sub">Ingredient notes</h3>
          <p className="health-intro">These come from the ingredient list. They say what is listed, not how much, so they are not rated.</p>
          <div className="concern-grid">
            {health.concerns.filter((item) => item.kind === "ingredient").map((item) => <Card key={item.id} item={item} product={product} />)}
          </div>
        </>
      )}
      {health.unclassified_reason && <div className="notice">{health.unclassified_reason}</div>}
      {health.not_supplied.length > 0 && <div className="notice">Not checked, because this record does not supply a usable value: {health.not_supplied.join(", ")}.</div>}
      <p className="fineprint">“High” and “Medium” are <a href={health.threshold_source.url} target="_blank" rel="noreferrer">UK front-of-pack bands</a>, not Indian law. Daily values are FSSAI’s. This is not medical advice; children, pregnancy and existing conditions change what is suitable.</p>
    </section>
  );
}

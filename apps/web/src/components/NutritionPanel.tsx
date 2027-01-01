import { useState } from "react";
import type { DiscoveryProduct } from "../api/client";
import { basisQuantity, formatNumber, formatPercent, ISSUE_TEXT, nutritionRows, servingsPerPack, type Basis } from "../lib/nutrition";

export function NutritionPanel({ product }: { product: DiscoveryProduct }) {
  const [basis, setBasis] = useState<Basis>("per100");
  const [custom, setCustom] = useState("50");
  const unit = product.basis_confirmed === false ? "g or ml" : product.nutrition_unit ?? "g";
  const quantity = basisQuantity(product, basis, custom);
  const servings = servingsPerPack(product);
  const size = (value: number | undefined) => (value === undefined ? null : `${formatNumber(value)} ${unit}`);
  const options: { id: Basis; label: string; available: boolean }[] = [
    { id: "per100", label: `Per 100 ${unit}`, available: true },
    { id: "serving", label: product.serving_amount ? `Per serving (${size(product.serving_amount.value)})` : "Per serving", available: Boolean(product.serving_amount) },
    { id: "pack", label: product.pack_amount ? `Whole pack (${size(product.pack_amount.value)})` : "Whole pack", available: Boolean(product.pack_amount) },
    { id: "custom", label: "Your amount", available: true },
  ];
  const reference = product.health?.reference;

  if (!product.nutrition_observations?.length) {
    return <section className="block panel"><h2>Nutrition</h2><p>Nutrition values have not been supplied for this product.</p></section>;
  }
  const rows = nutritionRows(product, quantity ?? 0);

  return (
    <section className="block panel nutrition-panel">
      <h2>Nutrition</h2>
      <div className="basis-switch" role="group" aria-label="Quantity">
        {options.map((option) => <button type="button" key={option.id} disabled={!option.available} aria-pressed={basis === option.id} className={basis === option.id ? "active" : ""} onClick={() => setBasis(option.id)}>{option.label}</button>)}
      </div>
      {basis === "custom" && <label className="basis-custom">Amount in {unit} <input type="number" min="1" max="50000" value={custom} onChange={(event) => setCustom(event.target.value)} /></label>}
      <p className="fineprint">
        {product.serving_size ? `Serving declared in the record: ${product.serving_size}.` : "No serving size in this record."}
        {servings !== null && servings > 1 && ` About ${formatNumber(servings)} servings in the ${size(product.pack_amount?.value)} pack.`}
        {servings === 1 && (product.label_check ? " The pack is one serving (confirmed on the pack photo)." : " The record gives one serving the same size as the pack; check this on the pack.")}
        {(!product.serving_amount || !product.pack_amount) && " A size that is missing or unclear is not estimated."}
      </p>
      {quantity === null ? <div className="notice">Enter an amount between 1 and 50000 {unit}.</div> : (
        <div className="nutrition-table">
          <table>
            <thead><tr><th>Nutrient</th><th>In {formatNumber(quantity)} {unit}</th><th>Share of daily value</th><th>Where it comes from</th></tr></thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <th scope="row">{row.label}{row.equivalent && <small>{row.equivalent}</small>}</th>
                  <td data-label="Amount">{row.amount === null ? <span className="muted">Not available</span> : `${formatNumber(row.amount)} ${row.unit}`}</td>
                  <td data-label="Daily value">{row.percent === null ? <span className="muted">{row.amount === null || row.issues.length ? "—" : "No FSSAI value"}</span> : formatPercent(row.percent)}</td>
                  <td data-label="Source">
                    {row.origin === "missing" ? <span className="muted">Not in the record</span> : row.origin === "calculated" ? <span className="badge calculated" title={row.derivation ?? undefined}>Calculated by Parakh</span> : <span className="badge">Open Food Facts</span>}
                    {row.derivation && <small>{row.derivation}</small>}
                    {row.issues.map((issue) => <small key={issue} className="issue">{ISSUE_TEXT[issue]}</small>)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="fineprint">
        Sodium and salt measure the same thing (salt = sodium × 2.5), so it is counted once. Total sugars count sugar from every source, including added sugars; labels do not state WHO’s “free sugars”.
        {reference && <> Daily values: <a href={reference.url} target="_blank" rel="noreferrer">{reference.authority} labelling regulations</a> ({reference.population.toLowerCase()}). FSSAI sets none for total sugars, protein, carbohydrates or fibre.</>}
        {" "}Nothing here has been checked by Parakh against the pack.
      </p>
    </section>
  );
}

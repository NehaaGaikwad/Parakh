import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type FoodDetail } from "../api/client";
import { prepText } from "../lib/swaps";
import { formatNumber } from "../lib/nutrition";

const NUTRIENTS = [
  ["energy", "Energy", "kcal"], ["protein", "Protein", "g"], ["carbohydrates", "Carbohydrate", "g"], ["sugars", "Total sugars", "g"],
  ["fiber", "Fibre", "g"], ["fat", "Total fat", "g"], ["saturated_fat", "Saturated fat", "g"], ["trans_fat", "Trans fat", "g"], ["sodium", "Sodium", "mg"],
] as const;

export function FoodPage() {
  const { foodId = "" } = useParams();
  const navigate = useNavigate();
  const [food, setFood] = useState<FoodDetail | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setFood(null); setError("");
    api.getFood(foodId).then((found) => { if (active) setFood(found); }).catch((reason: Error) => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, [foodId]);

  if (error) return <div className="empty-state tall" role="alert">{error}</div>;
  if (!food) return <div className="empty-state tall" role="status">Loading…</div>;
  return (
    <section className="block">
      <button type="button" className="link-button" onClick={() => navigate(-1)}>← Back</button>
      <div className="food-page">
        <div>
          {food.image && <img src={food.image} alt={food.name} />}
          {food.image_credit && <p className="fineprint">Photo: <a href={food.image_credit.source} target="_blank" rel="noreferrer">{food.image_credit.author}, {food.image_credit.license}</a></p>}
        </div>
        <div>
          <span className="card-brand">{food.group.replace("_", " ")}</span>
          <h1>{food.name}</h1>
          {food.also.length > 0 && <p className="swap-meta">Also called {food.also.join(", ")}.</p>}
          <p>{food.method}</p>
          <p className="swap-meta">{[prepText(food.prep_minutes), food.serving_g && `Serving: ${formatNumber(food.serving_g)} g of ingredients`].filter(Boolean).join(" · ")}</p>
          <p className="swap-note">{food.allergen_text}</p>
          {food.ingredients.length > 0 && (
            <>
              <h2>Ingredients for one serving</h2>
              <ul>{food.ingredients.map((item) => <li key={item.name}>{item.name.charAt(0).toUpperCase() + item.name.slice(1)}: {formatNumber(item.grams)} g</li>)}</ul>
            </>
          )}
          <h2>Nutrition per serving</h2>
          {Object.keys(food.per_serving).length === 0 ? <p>We have no composition data for this food, so no numbers are shown.</p> : (
            <table>
              <tbody>{NUTRIENTS.map(([key, label, unit]) => <tr key={key}><th scope="row">{label}</th><td>{key in food.per_serving ? `${formatNumber(food.per_serving[key])} ${unit}` : "not listed"}</td></tr>)}</tbody>
            </table>
          )}
          {food.source && <p className="fineprint">Calculated from ingredient values in <a href={food.source.url} target="_blank" rel="noreferrer">{food.source.label}</a>. Your recipe, oil and salt will change them.</p>}
        </div>
      </div>
    </section>
  );
}

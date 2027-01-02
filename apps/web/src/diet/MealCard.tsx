import { useState } from "react";
import { Link } from "react-router-dom";
import { formatNumber } from "../lib/nutrition";
import { diet } from "./api";
import { dayLabel, isDue, localDay } from "./lib";
import type { Meal, PlanItem } from "./types";

const amount = (item: PlanItem) => item.measure ?? `${formatNumber(item.portion)} serving${item.portion === 1 ? "" : "s"}${item.serving_g ? ` · ${item.serving_g} g` : ""}`;

export function MealCard({ meal, onChange, reminder }: { meal: Meal; onChange: () => void; reminder?: boolean }) {
  const [swap, setSwap] = useState<number | null>(null);
  const [options, setOptions] = useState<PlanItem[] | null>(null);
  const [seen, setSeen] = useState<string[]>([]);
  const [have, setHave] = useState("");
  const [error, setError] = useState("");
  const act = async (work: Promise<unknown>) => {
    setError("");
    try { await work; onChange(); } catch (reason) { setError(reason instanceof Error ? reason.message : "That did not work."); }
  };
  const load = (item: number, skip: string[]) => {
    setSwap(item); setOptions(null); setSeen(skip); setError("");
    diet.alternatives(meal.id, item, have, skip).then((found) => setOptions(found.options)).catch((reason: Error) => { setOptions([]); setError(reason.message); });
  };
  const values = meal.nutrition?.values;
  const due = isDue(meal.day, meal.time);

  return (
    <article className={`diet-card meal ${meal.status}`}>
      <header>
        <div><span className="card-brand">{meal.slot_name}{meal.substituted && " · swapped"}</span><h3>{meal.title ?? meal.items.map((item) => item.name).join(" + ")}</h3></div>
        <label className="meal-time">{reminder ? "Reminder" : "Time"}<input type="time" defaultValue={meal.time} key={meal.time} onBlur={(event) => { if (event.target.value && event.target.value !== meal.time) void act(diet.updateMeal(meal.id, { time: event.target.value })); }} /></label>
      </header>
      <div className="meal-items">
      {meal.items.map((item, index) => (
        <div className="meal-item" key={item.food_id}>
          {item.image ? <img src={item.image} alt={item.name} loading="lazy" /> : <span className="meal-noimage">{item.name}</span>}
          <div>
            <b>{item.has_page === false ? item.name : <Link to={`/foods/${item.food_id}`}>{item.name}</Link>}</b>
            <small>{amount(item)}{item.prep_minutes != null && ` · ${item.prep_minutes ? `${item.prep_minutes} min` : "no preparation"}`}</small>
            <small>{item.nutrients.energy != null && `${Math.round(item.nutrients.energy)} kcal`}{item.nutrients.protein != null && ` · ${formatNumber(item.nutrients.protein)} g protein`}</small>
            <details>
              <summary>{item.method ? "Ingredients and method" : "Ingredients"}</summary>
              <p>{item.ingredients.map((part) => `${part.name} ${formatNumber(part.grams)} g`).join(", ")}</p>
              {item.method && <p>{item.method}</p>}
              {item.notes?.length ? <p className="fineprint">Estimate: {item.notes.join("; ")}.</p> : null}
              <p className="swap-note">{item.allergens}</p>
              {item.image_credit && <p className="fineprint">Photo: <a href={item.image_credit.source} target="_blank" rel="noreferrer">{item.image_credit.author}, {item.image_credit.license}</a></p>}
            </details>
          </div>
          <button type="button" className="link-button" onClick={() => (swap === index ? setSwap(null) : load(index, []))}>{swap === index ? "Close" : "Swap"}</button>
        </div>
      ))}
      </div>
      {swap !== null && (
        <div className="swap-box">
          <form onSubmit={(event) => { event.preventDefault(); load(swap, []); }}><input value={have} onChange={(event) => setHave(event.target.value)} placeholder="Ingredients you have at home, e.g. besan, curd" aria-label="Ingredients you have" /><button type="submit" className="ghost-button">Find</button></form>
          {!options && <p role="status">Looking…</p>}
          {options?.map((option) => (
            <button type="button" key={option.food_id} className="swap-option" onClick={() => { setSwap(null); void act(diet.replace(meal.id, swap, option.food_id)); }}>
              {option.image && <img src={option.image} alt="" />}
              <span><b>{option.name}</b><small>{amount(option)} · {Math.round(option.nutrients.energy ?? 0)} kcal · {formatNumber(option.nutrients.protein ?? 0)} g protein</small></span>
            </button>
          ))}
          {options && options.length === 0 && <p>No other food fits your choices.</p>}
          {options && options.length > 0 && <button type="button" className="link-button" onClick={() => load(swap, [...seen, ...options.map((option) => option.food_id)])}>Show others</button>}
        </div>
      )}
      <footer>
      {values && (
        <p className="meal-totals">{values.energy} kcal · Protein {values.protein} g · Carbs {values.carbohydrates} g · Fat {values.fat} g · Fibre {values.fiber} g
          {meal.nutrition!.partial.length > 0 && <small> (some values are incomplete)</small>}</p>
      )}
      {error && <p className="notice" role="alert">{error}</p>}
      <div className="meal-actions">
        {meal.status === "planned" ? (
          <>
            <button type="button" className="primary-button" disabled={!due} onClick={() => void act(diet.updateMeal(meal.id, { status: "completed" }))}>Done</button>
            <button type="button" className="ghost-button" onClick={() => void act(diet.updateMeal(meal.id, { status: "skipped" }))}>Skip</button>
            {!due && <small className="meal-wait">Done unlocks {meal.day === localDay() ? "at" : `on ${dayLabel(meal.day)} at`} {meal.time}</small>}
          </>
        ) : (
          <><span>{meal.status === "completed" ? "✓ Completed" : "Skipped"}</span><button type="button" className="link-button" onClick={() => void act(diet.updateMeal(meal.id, { status: "planned" }))}>Undo</button></>
        )}
      </div>
      </footer>
    </article>
  );
}

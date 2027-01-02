import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Icon } from "../components/Icon";
import { diet } from "./api";
import { SLOTS, addDays, adherence, dayLabel, localDay, nextMeal } from "./lib";
import { MealCard } from "./MealCard";
import { Onboarding } from "./Onboarding";
import { Reminders } from "./Reminders";
import type { Evidence, Plan, Profile, ProfileResponse, Progress, Reminder } from "./types";

const TABS = [["today", "Today"], ["week", "Week"], ["progress", "Progress"], ["reminders", "Reminders"], ["me", "My details"]] as const;
type Tab = (typeof TABS)[number][0];

function OwnMeal({ day, onAdded }: { day: string; onAdded: () => void }) {
  const [slot, setSlot] = useState<string>("lunch");
  const [time, setTime] = useState("13:30");
  const [title, setTitle] = useState("");
  const [error, setError] = useState("");
  return (
    <details className="diet-card">
      <summary>Add a meal of your own</summary>
      <form className="diet-fields" onSubmit={(event) => { event.preventDefault(); diet.addMeal({ day, slot, time, title }).then(() => { setTitle(""); setError(""); onAdded(); }).catch((reason: Error) => setError(reason.message)); }}>
        <label>Meal<select value={slot} onChange={(event) => { setSlot(event.target.value); setTime(SLOTS.find(([key]) => key === event.target.value)![2]); }}>{SLOTS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <label>Time<input type="time" required value={time} onChange={(event) => setTime(event.target.value)} /></label>
        <label>What you will eat<input required minLength={2} maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} /></label>
        <button type="submit" className="ghost-button">Add (replaces that meal)</button>
        {error && <p className="notice" role="alert">{error}</p>}
      </form>
    </details>
  );
}

function DueReminders({ items, onChange }: { items: Reminder[]; onChange: () => void }) {
  const due = items.filter((item) => item.status === "sent");
  const upcoming = items.find((item) => item.status === "pending");
  const at = (value: string) => new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return (
    <div className="diet-card">
      <h3>Reminders</h3>
      {due.slice(-3).map((item) => (
        <div className="due" key={item.id}>
          <span><b>{item.title}</b> {item.body}</span>
          <button type="button" className="link-button" onClick={() => void diet.snooze(item.id, 15).then(onChange)}>Snooze 15 min</button>
          <button type="button" className="link-button" onClick={() => void diet.dismiss(item.id).then(onChange)}>Dismiss</button>
        </div>
      ))}
      <p className="fineprint">{upcoming ? `Next: ${upcoming.title} at ${at(upcoming.due_at)}` : due.length ? "" : "Nothing coming up today."}</p>
    </div>
  );
}

function ProgressView({ today }: { today: string }) {
  const [days, setDays] = useState(7);
  const [data, setData] = useState<Progress | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { setData(null); diet.progress(today, days).then(setData).catch((reason: Error) => setError(reason.message)); }, [today, days]);
  if (!data) return <div className="empty-state" role="status">{error || "Loading…"}</div>;
  const rate = adherence(data.total);
  return (
    <>
      <div className="chips">{[7, 28].map((count) => <button type="button" key={count} className={days === count ? "active" : ""} onClick={() => setDays(count)}>Last {count} days</button>)}</div>
      <div className="diet-stats">
        <div className="diet-card"><small>Completed</small><b>{data.total.completed}</b></div>
        <div className="diet-card"><small>Skipped</small><b>{data.total.skipped}</b></div>
        <div className="diet-card"><small>Swapped</small><b>{data.total.substituted}</b></div>
        <div className="diet-card"><small>Of marked meals, done</small><b>{rate === null ? "–" : `${rate}%`}</b></div>
      </div>
      <div className="diet-card">
        <h3>Day by day</h3>
        <div className="diet-chart">
          {data.days.map((day) => (
            <div key={day.day} title={`${dayLabel(day.day)}: ${day.completed} of ${day.planned} completed`}>
              <span style={{ height: `${day.planned ? (day.completed / day.planned) * 100 : 0}%` }} />
              <small>{day.day.slice(8)}</small>
            </div>
          ))}
        </div>
        {data.hardest ? <p>{data.hardest} is the meal you miss most. A quicker option or a different time may help.</p> : <p className="fineprint">Mark meals done or skipped to see patterns.</p>}
        <p className="fineprint">Reminders snoozed: {data.reminders.snoozed} · dismissed: {data.reminders.dismissed}. Following a plan does not by itself guarantee any health result.</p>
      </div>
    </>
  );
}

export function DietPage() {
  const auth = useAuth();
  const [tab, setTab] = useState<Tab>("today");
  const [me, setMe] = useState<ProfileResponse | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [due, setDue] = useState<Reminder[]>([]);
  const [sources, setSources] = useState<Evidence | null>(null);
  const [day, setDay] = useState(localDay());
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notes, setNotes] = useState<string[]>([]);
  const today = localDay();
  const signedIn = auth.state.status === "signedIn";
  const fail = (reason: unknown) => setError(reason instanceof Error ? reason.message : "Something went wrong.");

  const reload = useCallback(() => {
    diet.plan(localDay(), 7).then(setPlan).catch(fail);
    diet.reminders().then((found) => setDue(found.items)).catch(() => setDue([]));
  }, []);
  useEffect(() => {
    if (!signedIn) return;
    diet.profile().then(setMe).catch(fail);
    diet.evidence().then(setSources).catch(() => setSources(null));
    reload();
    const timer = window.setInterval(() => { diet.reminders().then((found) => setDue(found.items)).catch(() => undefined); }, 60_000);
    return () => window.clearInterval(timer);
  }, [signedIn, reload]);

  if (!signedIn) {
    return (
      <section className="diet-landing">
        <div className="diet-landing-copy">
          <span className="eyebrow">Diet Plan</span>
          <h1>Eat well, on your schedule</h1>
          <p>Everyday Indian meals built around your routine, with reminders and progress. Sign in so your plan stays private.</p>
          <div className="actions"><Link className="primary-button" to="/register" state={{ from: "/diet" }}>Create my plan</Link><Link className="ghost-button" to="/login" state={{ from: "/diet" }}>Sign in</Link></div>
          <p className="fineprint">General information, not medical advice. Not reviewed by a doctor or dietitian.</p>
        </div>
        <div className="diet-landing-art">
          {["dal-roti", "idli-sambar", "vegetable-poha", "fruit-bowl"].map((id) => <img key={id} src={`/assets/foods/${id}.jpg`} alt="" />)}
        </div>
        <ul className="diet-landing-points">
          <li><Icon name="plan" /><b>A week in one tap</b><span>Meals that fit your diet, allergies and kitchen.</span></li>
          <li><Icon name="history" /><b>Reminders that wait for you</b><span>Snooze, pause or set quiet hours.</span></li>
          <li><Icon name="compare" /><b>Swap any dish</b><span>Use what you already have at home.</span></li>
        </ul>
      </section>
    );
  }
  if (!me) return <div className="empty-state tall" role="status">{error || "Loading…"}</div>;

  const save = async (profile: Profile) => {
    const saved = await diet.saveProfile(profile);
    setMe(saved); setEditing(false); setTab("today"); setError(""); setNotes([]);
    // New details mean new meals, without having to ask for them.
    if (saved.screening?.allowed) setNotes((await diet.generate(localDay(), 7)).notes);
    reload();
  };
  const generate = (days: 1 | 7, replace: boolean) => {
    setBusy(true); setError("");
    diet.generate(today, days, replace).then((made) => { setNotes(made.notes); reload(); }).catch(fail).finally(() => setBusy(false));
  };
  const allowed = me.screening?.allowed;
  const shown = plan?.days.find((entry) => entry.day === (tab === "today" ? today : day));
  const done = shown?.meals.filter((meal) => meal.status === "completed").length ?? 0;
  const next = shown && tab === "today" ? nextMeal(shown.meals, new Date().toTimeString().slice(0, 5)) : null;

  return (
    <section className="diet">
      <div className="page-head">
        <span className="eyebrow">Diet Plan</span>
        <h1>Eat well, on your schedule</h1>
        <p className="fineprint">{me.review_notice}</p>
      </div>
      {!me.profile || editing ? <Onboarding initial={me.profile} onSave={save} onCancel={editing ? () => setEditing(false) : undefined} /> : (
        <>
          <nav className="chips diet-tabs" aria-label="Diet plan sections">{TABS.map(([key, label]) => <button type="button" key={key} className={tab === key ? "active" : ""} aria-current={tab === key} onClick={() => { setTab(key); setError(""); if (key === "today" || key === "week") reload(); }}>{label}</button>)}</nav>
          {error && <p className="notice" role="alert">{error}</p>}
          {(tab === "today" || tab === "week") && (
            <>
              {!allowed && <div className="notice">{me.screening?.reasons.join(" ")} You can still add your own meals below.</div>}
              {[...(me.screening?.notes ?? []), ...notes].filter((note, index, all) => all.indexOf(note) === index).map((note) => <p className="notice" key={note}>{note}</p>)}
              {allowed && me.targets?.care.map((care) => (
                <div className="diet-card" key={care.condition}>
                  <h3>Your plan for {care.condition.replace("_", " ").replace("hypertension", "high blood pressure").replace("heart", "heart health")}</h3>
                  <ul>{care.points.map((point) => <li key={point}>{point}</li>)}</ul>
                  {sources?.sources[care.source] && <p className="fineprint">Source: <a href={sources.sources[care.source].url} target="_blank" rel="noreferrer">{sources.sources[care.source].title}</a>, {sources.sources[care.source].organisation}</p>}
                </div>
              ))}
              {tab === "week" && plan?.days.some((entry) => entry.meals.length > 0) && (
                <div className="diet-card week-glance">
                  <h3>Your week at a glance</h3>
                  {plan.days.map((entry) => (
                    <button type="button" key={entry.day} className={day === entry.day ? "active" : ""} aria-pressed={day === entry.day} onClick={() => setDay(entry.day)}>
                      <b>{dayLabel(entry.day)}<small>{entry.nutrition.values.energy} kcal</small></b>
                      {["breakfast", "lunch", "dinner"].map((slot) => {
                        const meal = entry.meals.find((found) => found.slot === slot);
                        return meal && <span key={slot}><small>{meal.slot_name}</small>{meal.title ?? meal.items.map((item) => item.name).join(", ")}</span>;
                      })}
                    </button>
                  ))}
                </div>
              )}
              {tab === "week" && <div className="chips">{Array.from({ length: 7 }, (_, index) => addDays(today, index)).map((entry) => <button type="button" key={entry} className={day === entry ? "active" : ""} onClick={() => setDay(entry)}>{dayLabel(entry)}</button>)}</div>}
              {tab === "today" && shown && shown.meals.length > 0 && (
                <>
                  <div className="diet-stats">
                    <div className="diet-card"><small>Next meal</small><b>{next ? `${next.slot_name} · ${next.time}` : "All done"}</b></div>
                    <div className="diet-card"><small>Meals completed</small><b>{done} of {shown.meals.length}</b></div>
                    <div className="diet-card"><small>Energy planned</small><b>{shown.nutrition.values.energy} kcal</b>{me.targets && <small>target about {me.targets.energy_kcal}</small>}</div>
                    <div className="diet-card"><small>Protein planned</small><b>{shown.nutrition.values.protein} g</b>{me.targets && <small>at least {me.targets.protein_g} g</small>}</div>
                  </div>
                  <DueReminders items={due} onChange={reload} />
                </>
              )}
              {allowed && (
                <div className="actions">
                  <button type="button" className="primary-button" disabled={busy} onClick={() => generate(7, false)}>{busy ? "Building…" : plan?.days.some((entry) => entry.meals.length) ? "Fill missing days" : "Create my week"}</button>
                  <button type="button" className="ghost-button" disabled={busy} onClick={() => generate(7, true)}>New meals for the week</button>
                </div>
              )}
              <div className="meal-list">{shown?.meals.map((meal) => <MealCard key={meal.id} meal={meal} onChange={reload} reminder />)}</div>
              {shown && shown.meals.length === 0 && <div className="empty-state">No meals planned for this day yet.</div>}
              <OwnMeal day={tab === "today" ? today : day} onAdded={reload} />
              {plan && <p className="fineprint">{plan.estimate_note}</p>}
            </>
          )}
          {tab === "progress" && <ProgressView today={today} />}
          {tab === "reminders" && <Reminders />}
          {tab === "me" && (
            <div className="diet-grid">
              <div className="diet-card">
                <h3>Your daily targets</h3>
                {me.targets ? (
                  <>
                    <p>About <b>{me.targets.energy_kcal} kcal</b>, <b>{me.targets.protein_g} g protein</b>, {me.targets.fiber_g} g fibre or more.</p>
                    <p>Keep under {me.targets.limits.sodium_mg} mg sodium, {me.targets.limits.free_sugars_g} g free sugars, {me.targets.limits.saturated_fat_g} g saturated fat and {me.targets.limits.fat_g} g fat.</p>
                    <ul>{me.targets.basis.map((line) => <li key={line}>{line}</li>)}</ul>
                  </>
                ) : <p>{me.screening?.reasons.join(" ")}</p>}
                <div className="actions">
                  <button type="button" className="ghost-button" onClick={() => setEditing(true)}>Change my details</button>
                  <button type="button" className="link-button" onClick={() => { if (window.confirm("Delete your diet profile, plans, reminders and history? This cannot be undone.")) diet.erase().then(() => diet.profile()).then((fresh) => { setMe(fresh); setPlan(null); setDue([]); }).catch(fail); }}>Delete my diet data</button>
                </div>
              </div>
              {me.targets && (
                <div className="diet-card">
                  <h3>Food groups for a day</h3>
                  <p className="fineprint">ICMR-NIN's plate, scaled to your energy figure.</p>
                  <table><tbody>{Object.entries(me.targets.food_groups).map(([name, grams]) => <tr key={name}><th scope="row">{name}</th><td>{grams} {name.includes("ml") ? "ml" : "g"}</td></tr>)}</tbody></table>
                </div>
              )}
              {sources && (
                <div className="diet-card">
                  <h3>Sources</h3>
                  <ul>{Object.values(sources.sources).map((source) => <li key={source.url}><a href={source.url} target="_blank" rel="noreferrer">{source.title}</a>, {source.organisation}. {source.used_for}</li>)}</ul>
                  <p className="fineprint">No meal plan here has been approved by a doctor or dietitian.</p>
                </div>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}

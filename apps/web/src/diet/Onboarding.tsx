import { useState } from "react";
import { SLOTS, words } from "./lib";
import type { Profile } from "./types";

const STEPS = ["About you", "Food", "Your day", "Check and agree"];
const ALLERGIES = [["milk", "Milk"], ["gluten", "Gluten"], ["soybeans", "Soya"], ["peanuts", "Peanuts"], ["nuts", "Tree nuts"], ["sesame", "Sesame"], ["egg", "Egg"]];
const CONDITIONS = [["diabetes", "Diabetes"], ["hypertension", "High blood pressure"], ["heart", "High cholesterol or heart disease"], ["fatty_liver", "Fatty liver"],
  ["pregnancy", "Pregnant"], ["breastfeeding", "Breastfeeding"], ["kidney", "Kidney disease"], ["liver", "Cirrhosis or other liver disease"],
  ["eating_disorder", "Eating disorder"], ["gut", "Serious digestive condition"], ["other", "Other medical condition"]];

const blank = (): Profile => ({
  age: 25, sex: "unspecified", height_cm: 165, weight_kg: 60, activity: "sedentary", goal: "healthy", diet: "vegetarian", allergies: [], dislikes: [], favourites: [],
  cuisines: [], conditions: [], meals: { breakfast: "08:30", lunch: "13:30", evening_snack: "17:00", dinner: "20:30" }, wake_time: null, sleep_time: null,
  exercise_time: null, trimester: 1, baby_months: 0, cooking: "self", kitchen: "full", max_prep_minutes: null, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata", consent: false,
});

export function Onboarding({ initial, onSave, onCancel }: { initial: Profile | null; onSave: (profile: Profile) => Promise<void>; onCancel?: () => void }) {
  const [step, setStep] = useState(0);
  const [form, setForm] = useState<Profile>(initial ?? blank);
  const [dislikes, setDislikes] = useState((initial?.dislikes ?? []).join(", "));
  const [favourites, setFavourites] = useState((initial?.favourites ?? []).join(", "));
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = <K extends keyof Profile>(key: K, value: Profile[K]) => setForm((old) => ({ ...old, [key]: value }));
  const toggle = (key: "allergies" | "conditions" | "cuisines", value: string) => set(key, form[key].includes(value) ? form[key].filter((item) => item !== value) : [...form[key], value]);
  const chips = (key: "allergies" | "conditions" | "cuisines", options: string[][]) => (
    <div className="chips">{options.map(([value, label]) => <button type="button" key={value} className={form[key].includes(value) ? "active" : ""} aria-pressed={form[key].includes(value)} onClick={() => toggle(key, value)}>{label}</button>)}</div>
  );
  const select = (label: string, key: "sex" | "activity" | "goal" | "diet" | "cooking" | "kitchen", options: string[][]) => (
    <label>{label}<select value={form[key]} onChange={(event) => set(key, event.target.value)}>{options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select></label>
  );
  const number = (label: string, key: "age" | "height_cm" | "weight_kg", min: number, max: number) => (
    <label>{label}<input type="number" required min={min} max={max} value={form[key] || ""} onChange={(event) => set(key, Number(event.target.value))} /></label>
  );
  const time = (label: string, key: "wake_time" | "sleep_time" | "exercise_time") => (
    <label>{label}<input type="time" value={form[key] ?? ""} onChange={(event) => set(key, event.target.value || null)} /></label>
  );

  const submit = async () => {
    if (step < STEPS.length - 1) { setStep(step + 1); return; }
    setSaving(true); setError("");
    try { await onSave({ ...form, dislikes: words(dislikes), favourites: words(favourites) }); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Your details could not be saved."); }
    finally { setSaving(false); }
  };

  return (
    <form className="diet-card diet-form" onSubmit={(event) => { event.preventDefault(); void submit(); }}>
      <p className="diet-steps">{STEPS.map((name, index) => <span key={name} className={index === step ? "active" : index < step ? "done" : ""}>{index + 1}. {name}</span>)}</p>
      {step === 0 && (
        <div className="diet-fields">
          {number("Age", "age", 5, 100)}{number("Height (cm)", "height_cm", 90, 230)}{number("Weight (kg)", "weight_kg", 20, 250)}
          {select("Sex (for energy figures)", "sex", [["unspecified", "Prefer not to say"], ["female", "Female"], ["male", "Male"]])}
          {select("Activity", "activity", [["sedentary", "Mostly sitting"], ["moderate", "Moderately active"], ["heavy", "Very active or heavy work"]])}
          {select("Goal", "goal", [["healthy", "Eat healthily"], ["balance", "Better balance"], ["consistency", "Regular meals"], ["weight_loss", "Manage weight"], ["weight_gain", "Gain weight"], ["muscle", "Build muscle"]])}
        </div>
      )}
      {step === 1 && (
        <>
          <div className="diet-fields">{select("Diet", "diet", [["vegetarian", "Vegetarian"], ["vegan", "Vegan"], ["eggetarian", "Eggetarian"], ["nonvegetarian", "Non-vegetarian"], ["any", "No preference"]])}</div>
          <p className="diet-label">Allergies or intolerances</p>{chips("allergies", ALLERGIES)}
          <p className="diet-label">Cuisine you enjoy</p>{chips("cuisines", [["north", "North Indian"], ["south", "South Indian"], ["west", "West Indian"], ["east", "East Indian"]])}
          <div className="diet-fields">
            <label>Foods you like (comma separated)<input value={favourites} onChange={(event) => setFavourites(event.target.value)} placeholder="rajma, banana" /></label>
            <label>Foods you avoid<input value={dislikes} onChange={(event) => setDislikes(event.target.value)} placeholder="tofu, beetroot" /></label>
          </div>
        </>
      )}
      {step === 2 && (
        <>
          <p className="diet-label">Which meals do you eat, and when?</p>
          <div className="diet-meals-pick">
            {SLOTS.map(([slot, label, usual]) => (
              <div key={slot}>
                <label><input type="checkbox" checked={slot in form.meals} onChange={(event) => { const meals = { ...form.meals }; if (event.target.checked) meals[slot] = usual; else delete meals[slot]; set("meals", meals); }} /> {label}</label>
                {slot in form.meals && <input type="time" required aria-label={`${label} time`} value={form.meals[slot]} onChange={(event) => set("meals", { ...form.meals, [slot]: event.target.value })} />}
              </div>
            ))}
          </div>
          <div className="diet-fields">
            {select("Who cooks?", "cooking", [["self", "I cook"], ["family", "Family cooks"], ["mess", "Hostel or mess"]])}
            {select("Kitchen", "kitchen", [["full", "Full kitchen"], ["basic", "Basic (quick meals)"], ["none", "No kitchen"]])}
            <label>Longest preparation (minutes)<input type="number" min={0} max={240} value={form.max_prep_minutes ?? ""} placeholder="Any" onChange={(event) => set("max_prep_minutes", event.target.value ? Number(event.target.value) : null)} /></label>
            {time("Wake up (optional)", "wake_time")}{time("Sleep (optional)", "sleep_time")}{time("Exercise (optional)", "exercise_time")}
          </div>
        </>
      )}
      {step === 3 && (
        <>
          <p className="diet-label">Do any of these apply to you?</p>{chips("conditions", CONDITIONS)}
          {form.conditions.includes("pregnancy") && (
            <div className="diet-fields">
              <label>Trimester<select value={form.trimester} onChange={(event) => set("trimester", Number(event.target.value))}><option value={1}>First (weeks 1–13)</option><option value={2}>Second (weeks 14–27)</option><option value={3}>Third (week 28 on)</option></select></label>
              <p className="fineprint">Enter your weight from before pregnancy in "About you".</p>
            </div>
          )}
          {form.conditions.includes("breastfeeding") && (
            <div className="diet-fields"><label>Baby's age in months<input type="number" min={0} max={36} value={form.baby_months} onChange={(event) => set("baby_months", Number(event.target.value))} /></label></div>
          )}
          <p className="fineprint">Plans are adjusted for the first six. For the others Parakh does not build a diet, but you can add your own meals and get reminders.</p>
          <label className="diet-consent"><input type="checkbox" required checked={form.consent} onChange={(event) => set("consent", event.target.checked)} /> Store these details, including any health information above, to plan my meals. I can delete them at any time.</label>
          <p className="fineprint">General information only. Not medical advice, and not reviewed by a doctor or dietitian.</p>
        </>
      )}
      {error && <p className="notice" role="alert">{error}</p>}
      <div className="actions">
        {step > 0 && <button type="button" className="ghost-button" onClick={() => setStep(step - 1)}>Back</button>}
        <button type="submit" className="primary-button" disabled={saving}>{step < STEPS.length - 1 ? "Continue" : saving ? "Saving…" : "Save my details"}</button>
        {onCancel && <button type="button" className="link-button" onClick={onCancel}>Cancel</button>}
      </div>
    </form>
  );
}

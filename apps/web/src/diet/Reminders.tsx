import { useEffect, useState, type ReactNode } from "react";
import { diet } from "./api";
import { SLOTS, keyBytes } from "./lib";
import type { ReminderSettings } from "./types";

type PushState = "unsupported" | "denied" | "off" | "on" | "unavailable";
const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
const subscription = async () => (await navigator.serviceWorker.getRegistration("/sw.js"))?.pushManager.getSubscription() ?? null;

function Notifications() {
  const [state, setState] = useState<PushState>("off");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!supported()) { setState("unsupported"); return; }
    if (Notification.permission === "denied") { setState("denied"); return; }
    subscription().then((found) => setState(found ? "on" : "off")).catch(() => setState("off"));
  }, []);
  const enable = async () => {
    setError("");
    try {
      // Asked only when the person presses the button.
      if ((await Notification.requestPermission()) !== "granted") { setState(Notification.permission === "denied" ? "denied" : "off"); return; }
      const { public_key: key } = await diet.pushKey();
      if (!key) { setState("unavailable"); return; }
      const registration = await navigator.serviceWorker.register("/sw.js");
      await navigator.serviceWorker.ready;
      const created = await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key) });
      await diet.subscribe(created.toJSON());
      setState("on");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Notifications could not be switched on."); }
  };
  const disable = async () => {
    const found = await subscription();
    if (found) { await diet.unsubscribe(found.endpoint); await found.unsubscribe(); }
    setState("off");
  };
  const text: Record<PushState, string> = {
    on: "Notifications are on for this browser.",
    off: "Get reminders even when Parakh is closed.",
    denied: "Notifications are blocked for this site. Allow them in your browser's site settings. Until then, reminders appear here in the app.",
    unsupported: "This browser cannot receive notifications. Reminders appear here in the app while it is open.",
    unavailable: "Notifications are not set up on this server. Reminders appear here in the app.",
  };
  return (
    <section className="diet-card set-group">
      <header>
        <div><h3>Notifications</h3><p>{text[state]}</p></div>
        {state === "off" && <button type="button" className="primary-button" onClick={() => void enable()}>Turn on</button>}
        {state === "on" && <button type="button" className="ghost-button" onClick={() => void disable()}>Turn off</button>}
      </header>
      {error && <p className="notice" role="alert">{error}</p>}
    </section>
  );
}

export function Reminders() {
  const [settings, setSettings] = useState<ReminderSettings | null>(null);
  const [message, setMessage] = useState("");
  useEffect(() => { diet.settings().then(setSettings).catch((reason: Error) => setMessage(reason.message)); }, []);
  if (!settings) return <div className="empty-state" role="status">{message || "Loading…"}</div>;
  const save = (next: ReminderSettings) => {
    setSettings(next); setMessage("");
    diet.saveSettings(next).then(() => setMessage("Saved.")).catch((reason: Error) => setMessage(reason.message));
  };
  const group = <K extends "meals" | "preparation" | "water" | "overview" | "weekly" | "quiet">(key: K, change: Partial<ReminderSettings[K]>) => save({ ...settings, [key]: { ...settings[key], ...change } });
  const toggle = (label: string, checked: boolean, change: (value: boolean) => void) => <input type="checkbox" role="switch" className="switch" aria-label={label} checked={checked} onChange={(event) => change(event.target.checked)} />;
  const row = (label: string, control: ReactNode) => <label className="set-row"><span>{label}</span>{control}</label>;
  const time = (label: string, value: string, change: (value: string) => void) => row(label, <input type="time" value={value} onChange={(event) => { if (event.target.value) change(event.target.value); }} />);
  const pause = (hours: number) => save({ ...settings, paused_until: hours ? new Date(Date.now() + hours * 3600_000).toISOString() : null });
  const paused = settings.paused_until && new Date(settings.paused_until) > new Date();

  const section = (title: string, note: string, control: ReactNode, children?: ReactNode) => (
    <section className="diet-card set-group">
      <header><div><h3>{title}</h3><p>{note}</p></div>{control}</header>
      {children}
    </section>
  );
  const flip = (slot: string) => group("meals", { disabled_slots: settings.meals.disabled_slots.includes(slot) ? settings.meals.disabled_slots.filter((item) => item !== slot) : [...settings.meals.disabled_slots, slot] });

  return (
    <div className="diet-settings">
      <Notifications />
      {section("Meals", "A nudge at each meal time. Change a time on the meal itself.", toggle("Meal reminders", settings.meals.enabled, (enabled) => group("meals", { enabled })), settings.meals.enabled && (
        <div className="chips set-chips">{SLOTS.map(([slot, label]) => { const on = !settings.meals.disabled_slots.includes(slot); return <button type="button" key={slot} className={on ? "active" : ""} aria-pressed={on} onClick={() => flip(slot)}>{label}</button>; })}</div>
      ))}
      {section("Get ingredients ready", "A reminder before you need to start cooking.", toggle("Preparation reminders", settings.preparation.enabled, (enabled) => group("preparation", { enabled })), settings.preparation.enabled &&
        row("Minutes before", <input type="number" min={5} max={240} defaultValue={settings.preparation.minutes_before} onBlur={(event) => group("preparation", { minutes_before: Math.min(240, Math.max(5, Number(event.target.value) || 30)) })} />))}
      {section("Daily overview", "Your meals for the day, once each morning.", toggle("Daily overview", settings.overview.enabled, (enabled) => group("overview", { enabled })), settings.overview.enabled &&
        time("Time", settings.overview.time, (value) => group("overview", { time: value })))}
      {section("Weekly planning", "Time to set up the week ahead.", toggle("Weekly planning", settings.weekly.enabled, (enabled) => group("weekly", { enabled })), settings.weekly.enabled && (
        <>
          {row("Day", <select value={settings.weekly.day} onChange={(event) => group("weekly", { day: Number(event.target.value) })}>{["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].map((name, index) => <option key={name} value={index}>{name}</option>)}</select>)}
          {time("Time", settings.weekly.time, (value) => group("weekly", { time: value }))}
          {row("Include grocery preparation", toggle("Include grocery preparation", settings.weekly.grocery, (grocery) => group("weekly", { grocery })))}
        </>
      ))}
      {section("Water", "How much you need depends on you, so no amount is set.", toggle("Water reminders", settings.water.enabled, (enabled) => group("water", { enabled })), settings.water.enabled && (
        <>
          {row("Every", <select value={settings.water.every_minutes} onChange={(event) => group("water", { every_minutes: Number(event.target.value) })}>{[60, 90, 120, 180, 240].map((minutes) => <option key={minutes} value={minutes}>{minutes / 60} h</option>)}</select>)}
          {time("From", settings.water.start, (start) => group("water", { start }))}
          {time("Until", settings.water.end, (end) => group("water", { end }))}
        </>
      ))}
      {section("Quiet hours", "Nothing is sent during these hours.", toggle("Quiet hours", settings.quiet.enabled, (enabled) => group("quiet", { enabled })), settings.quiet.enabled && (
        <>
          {time("From", settings.quiet.start, (start) => group("quiet", { start }))}
          {time("Until", settings.quiet.end, (end) => group("quiet", { end }))}
        </>
      ))}
      {section("Pause all reminders", paused ? `Paused until ${new Date(settings.paused_until!).toLocaleString()}` : "Reminders are active.", (
        <div className="meal-actions">
          {paused ? <button type="button" className="ghost-button" onClick={() => pause(0)}>Resume</button>
            : <><button type="button" className="ghost-button" onClick={() => pause(24)}>1 day</button><button type="button" className="ghost-button" onClick={() => pause(168)}>1 week</button></>}
        </div>
      ))}
      {message && <p className="fineprint" role="status">{message}</p>}
    </div>
  );
}

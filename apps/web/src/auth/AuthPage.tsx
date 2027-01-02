import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { Icon } from "../components/Icon";
import { useAuth } from "./AuthContext";

export function AuthPage({ initialMode = "login" }: { initialMode?: "login" | "register" }) {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const destination = (location.state as { from?: string } | null)?.from ?? "/scan";
  const [mode, setMode] = useState<"login" | "register">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (auth.state.status === "signedIn") return <Navigate to={destination} replace />;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError("");
    try {
      await (mode === "login" ? auth.login(email, password) : auth.register(email, password));
      navigate(destination, { replace: true });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Something went wrong. Please try again.");
    } finally { setBusy(false); }
  };

  const registering = mode === "register";
  return (
    <div className="auth-shell">
    <aside className="auth-art">
      <h2>Know your food.</h2>
      <ul>
        <li><Icon name="scan" size={18} /> Scan a pack and read it clearly</li>
        <li><Icon name="plan" size={18} /> Plan meals and get reminders</li>
        <li><Icon name="bookmark" size={18} /> Keep your scans and saves private</li>
      </ul>
    </aside>
    <section className="auth-page">
      <span className="eyebrow">{registering ? "Create your account" : "Welcome back"}</span>
      <h1>{registering ? "Create an account" : "Sign in"}</h1>
      <p>An account keeps your label scans and corrections private to you. Browsing products does not need one.</p>
      <form className="auth-form" onSubmit={submit} noValidate>
        <label htmlFor="auth-email">Email</label>
        <input id="auth-email" type="email" autoComplete="email" inputMode="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
        <label htmlFor="auth-password">Password</label>
        <input id="auth-password" type="password" autoComplete={registering ? "new-password" : "current-password"} minLength={registering ? 12 : undefined} value={password} onChange={(event) => setPassword(event.target.value)} aria-describedby={registering ? "auth-password-hint" : undefined} required />
        {registering && <small id="auth-password-hint">At least 12 characters. A few ordinary words together work well.</small>}
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button type="submit" className="primary-button" disabled={busy || !email || !password}>{busy ? "Please wait…" : registering ? "Create account" : "Sign in"}</button>
      </form>
      <button type="button" className="auth-switch" onClick={() => { setMode(registering ? "login" : "register"); setError(""); }}>
        {registering ? "Already have an account? Sign in" : "New to Parakh? Create an account"}
      </button>
    </section>
    </div>
  );
}

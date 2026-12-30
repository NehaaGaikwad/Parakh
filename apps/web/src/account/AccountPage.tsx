import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type RetentionPolicy } from "../api/client";
import { useAuth } from "../auth/AuthContext";

export function AccountPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [policy, setPolicy] = useState<RetentionPolicy | null>(null);
  const [password, setPassword] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<{ status: string; backupDue: string | null } | null>(null);
  useEffect(() => { api.retentionPolicy().then(setPolicy).catch(() => setPolicy(null)); }, []);

  if (auth.state.status === "loading") return <section className="collection-page" role="status">Checking your session…</section>;
  if (busy && !result) return <section className="collection-page account-page" role="status"><h1>Deleting your account…</h1><p>Please keep this page open.</p></section>;
  if (result) {
    return (
      <section className="collection-page account-page">
        <h1>{result.status === "completed" ? "Your account has been deleted" : "Your account is being deleted"}</h1>
        {result.status === "completed"
          ? <p>Your account, label photos, scans, extracted text and saved products have been removed.{result.backupDue ? ` Encrypted backups may still hold copies until ${new Date(result.backupDue).toLocaleDateString()}; they cannot be restored into the live service for you.` : ""}</p>
          : <p>You have been signed out and your account is locked. Removal could not finish immediately and will be retried automatically; nothing further is needed from you.</p>}
        <Link className="primary-button" to="/">Back to home</Link>
      </section>
    );
  }
  if (auth.state.status === "signedOut") return <section className="collection-page account-page"><h1>Account &amp; privacy</h1><Link className="primary-button" to="/login">Sign in</Link></section>;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!confirmed || !password || busy) return;
    setBusy(true); setError("");
    try {
      const status = await auth.deleteAccount(password);
      setResult({ status: status.status, backupDue: status.backup_purge_due_at });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The account could not be deleted. Try again.");
    } finally { setBusy(false); }
  };
  return (
    <section className="collection-page account-page">
      <span className="eyebrow">Signed in as {auth.state.user.email}</span>
      <h1>Account &amp; privacy</h1>
      <h2>How long we keep things</h2>
      {policy ? (
        <>
          <ul className="policy-list">
            <li>Label photos: removed automatically after <b>{policy.original_images_days} days</b>.</li>
            <li>Unfinished scans with no extraction: removed after {policy.abandoned_scans_hours} hours.</li>
            <li>Extracted text and your corrections: {policy.ocr_text_and_corrections}.</li>
            <li>Security audit records: {policy.audit_events_days} days, with personal details removed when an account is deleted.</li>
          </ul>
          <p className="policy-note">These periods are provisional engineering defaults and are still subject to legal review.</p>
        </>
      ) : <p>The retention policy could not be loaded.</p>}
      <h2>Delete my account</h2>
      <p>This permanently removes your account, stored label photos, scans, extracted text, corrections you made, saved products and history. It cannot be undone. Shared product catalogue entries are not affected. Records that a reviewer independently verified may be kept without any link to you.</p>
      <form className="auth-form" onSubmit={(event) => void submit(event)}>
        <label htmlFor="delete-password">Confirm your password</label>
        <input id="delete-password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} />
        <label className="check-row"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /> I understand this is permanent.</label>
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button type="submit" className="danger-button" disabled={!confirmed || !password || busy}>{busy ? "Deleting…" : "Delete my account"}</button>
      </form>
    </section>
  );
}

import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiRequestError, type ScanSummary } from "../api/client";
import { useAuth } from "../auth/AuthContext";

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "unknown date");

/** Fetches a private image with the session cookie; the object URL lives only as long as the thumbnail. */
function Thumbnail({ scanId, imageId, label }: { scanId: string; imageId: string; label: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true; let created: string | null = null;
    api.scanImageBlob(scanId, imageId).then((blob) => { if (!active) return; created = URL.createObjectURL(blob); setUrl(created); }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; if (created) URL.revokeObjectURL(created); };
  }, [scanId, imageId]);
  if (failed) return <div className="scan-thumb scan-thumb-empty" role="img" aria-label={`${label} unavailable`}>Unavailable</div>;
  return url ? <img className="scan-thumb" src={url} alt={label} /> : <div className="scan-thumb scan-thumb-empty" aria-hidden="true" />;
}

function ScanCard({ scan, onChanged }: { scan: ScanSummary; onChanged: () => void }) {
  const [detail, setDetail] = useState<ScanSummary | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => { api.getScan(scan.id).then(setDetail).catch((reason: Error) => setError(reason.message)); }, [scan.id]);
  useEffect(load, [load]);
  const act = async (work: () => Promise<void>, done: () => void) => { setBusy(true); setError(""); try { await work(); done(); } catch (reason) { setError(reason instanceof Error ? reason.message : "That did not work. Try again."); } finally { setBusy(false); } };
  const images = detail?.images ?? [];
  return (
    <li className="scan-card">
      <div className="scan-card-head">
        <div><b>Label scan · {when(scan.created_at)}</b><small>{scan.barcode ? `Barcode ${scan.barcode} · ` : ""}{scan.extraction_runs.length} extraction{scan.extraction_runs.length === 1 ? "" : "s"} · {scan.image_count} stored image{scan.image_count === 1 ? "" : "s"}</small></div>
        <button type="button" className="danger-button" disabled={busy} onClick={() => { if (window.confirm("Delete this scan, its stored images and its extracted text and corrections? This cannot be undone.")) void act(() => api.deleteScan(scan.id), onChanged); }}>Delete scan</button>
      </div>
      <div className="scan-images">
        {images.map((image) => image.status === "active" ? (
          <figure key={image.id}>
            <Thumbnail scanId={scan.id} imageId={image.id} label={`Label photo from ${when(scan.created_at)}`} />
            <figcaption>{image.retention_expires_at ? `Removed automatically after ${when(image.retention_expires_at)}` : ""}<button type="button" className="link-button" disabled={busy} onClick={() => void act(() => api.deleteScanImage(scan.id, image.id), load)}>Delete photo</button></figcaption>
          </figure>
        ) : (
          <figure key={image.id}><div className="scan-thumb scan-thumb-empty">Photo removed</div><figcaption>{image.deletion_reason === "retention" ? "Removed at the end of the retention period" : "Deleted"}. Extracted text is kept.</figcaption></figure>
        ))}
      </div>
      {error && <p className="auth-error" role="alert">{error}</p>}
    </li>
  );
}

export function ScansPage() {
  const auth = useAuth();
  const [scans, setScans] = useState<ScanSummary[] | null>(null);
  const [error, setError] = useState("");
  const alive = useRef(true);
  const refresh = useCallback(() => { api.listScans(50).then((result) => { if (alive.current) setScans(result.scans); }).catch((reason: unknown) => { if (alive.current) setError(reason instanceof ApiRequestError && reason.status === 401 ? "Sign in to see your scans." : "We could not load your scans."); }); }, []);
  useEffect(() => { alive.current = true; if (auth.state.status === "signedIn") refresh(); return () => { alive.current = false; }; }, [auth.state.status, refresh]);
  if (auth.state.status === "loading") return <section className="collection-page" role="status">Checking your session…</section>;
  if (auth.state.status === "signedOut") return <section className="collection-page"><span className="eyebrow">Your account</span><h1>Your scans</h1><div className="auth-required"><b>Sign in to see your scans</b><p>Label photos are private to your account.</p><Link className="primary-button" to="/login">Sign in</Link></div></section>;
  return (
    <section className="collection-page">
      <span className="eyebrow">Your account</span>
      <h1>Your scans</h1>
      <p>Original label photos are stored privately for your account only and removed automatically after the retention period. Extracted text and your corrections stay until you delete the scan or your account.</p>
      {error && <p className="auth-error" role="alert">{error}</p>}
      {scans === null && !error && <div className="empty-state" role="status">Loading…</div>}
      {scans?.length === 0 && <div className="empty-state">No scans yet. Upload a label on the Scan page to see it here.</div>}
      {scans && scans.length > 0 && <ul className="scan-list">{scans.map((scan) => <ScanCard key={scan.id} scan={scan} onChanged={refresh} />)}</ul>}
    </section>
  );
}

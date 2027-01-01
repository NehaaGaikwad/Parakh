import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Icon } from "../components/Icon";
import { labelReports } from "../lib/labelReports";
import { persistExtraction } from "../lib/scanPersistence";
import { canApplyUploadResult, canStartAnalysis, type UploadState } from "../lib/uploadState";

type Detector = { detect(source: ImageBitmapSource): Promise<{ rawValue: string }[]> };
type DetectorConstructor = new (options?: { formats?: string[] }) => Detector;
type Nutrients = Record<string, { value: number; unit: string | null; raw: string; confidence: number }>;

function BarcodeScanner({ onFound }: { onFound: (barcode: string) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const timer = useRef<number | null>(null);
  const [active, setActive] = useState(false);
  const [message, setMessage] = useState("Point your camera at the barcode on the pack.");

  const stop = () => {
    if (timer.current !== null) window.clearInterval(timer.current);
    timer.current = null;
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    setActive(false);
  };
  useEffect(() => stop, []);

  const start = async () => {
    const Constructor = (window as typeof window & { BarcodeDetector?: DetectorConstructor }).BarcodeDetector;
    if (!Constructor || !navigator.mediaDevices?.getUserMedia) {
      setMessage("This browser cannot read barcodes from the camera. Type the number printed under the bars instead.");
      return;
    }
    try {
      stop();
      stream.current = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } } });
      if (!video.current) return stop();
      video.current.srcObject = stream.current;
      await video.current.play();
      setActive(true);
      setMessage("Hold the barcode inside the frame.");
      const detector = new Constructor({ formats: ["ean_13", "ean_8", "upc_a", "upc_e"] });
      timer.current = window.setInterval(() => {
        if (!video.current || video.current.readyState < 2) return;
        void detector.detect(video.current).then((codes) => {
          const code = codes[0]?.rawValue?.trim();
          if (code && timer.current !== null) { stop(); onFound(code); }
        }).catch(() => undefined);
      }, 400);
    } catch {
      stop();
      setMessage("Camera unavailable. Allow camera access, or type the barcode number.");
    }
  };

  return (
    <>
      <div className={`viewfinder ${active ? "live" : ""}`}>
        <video ref={video} muted playsInline />
        <div className="viewfinder-frame" />
        {!active && <button type="button" className="primary-button" onClick={() => void start()}><Icon name="camera" /> Start camera</button>}
        {active && <button type="button" className="ghost-button" onClick={stop}>Stop camera</button>}
      </div>
      <p className="fineprint" role="status">{message}</p>
    </>
  );
}

export function ScanPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const auth = useAuth();
  const input = useRef<HTMLInputElement>(null);
  const request = useRef(0);
  const [barcode, setBarcode] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [state, setState] = useState<UploadState>("idle");
  const [message, setMessage] = useState("");
  const [nutrition, setNutrition] = useState<Nutrients | null>(null);
  const [ingredients, setIngredients] = useState<string[]>([]);
  const [reportId, setReportId] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState(false);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const lookup = (value: string) => { const code = value.trim(); if (code) navigate(`/products/${encodeURIComponent(code)}`); };

  const choose = (next: File) => {
    request.current += 1;
    setPreview(URL.createObjectURL(next));
    setFile(next); setState("selected"); setNutrition(null); setIngredients([]); setReportId(null);
    setMessage("Photo selected. Start the analysis when ready.");
    if (input.current) input.current.value = "";
  };

  const analyse = () => {
    if (!canStartAnalysis(state, Boolean(file)) || !file) return;
    const token = request.current + 1;
    request.current = token;
    setState("analysing"); setMessage("Reading the label…");
    void Promise.allSettled([api.extractNutrition(file), api.extractIngredients(file)]).then(([nutritionResult, ingredientResult]) => {
      if (!canApplyUploadResult(request.current, token)) return;
      const nutrients = nutritionResult.status === "fulfilled" ? nutritionResult.value.nutrients : {};
      const tokens = ingredientResult.status === "fulfilled" ? ingredientResult.value.tokens : [];
      const count = Number(nutritionResult.status === "fulfilled") + Number(ingredientResult.status === "fulfilled");
      setNutrition(nutrients); setIngredients(tokens);
      if (!count) {
        const reason = nutritionResult.status === "rejected" ? nutritionResult.reason : ingredientResult.status === "rejected" ? ingredientResult.reason : null;
        setState("failed"); setMessage(reason instanceof Error ? reason.message : "We could not read this image. Try a sharp, well-lit label photo."); return;
      }
      setState("completed"); setMessage(count === 2 ? "Done. Check every value against the pack." : "Only part of the label was read. Check the pack before relying on it.");
      const report = labelReports.saveExtraction({ barcode: barcode.trim() || null, originalNutrition: nutrients, originalIngredients: tokens });
      setReportId(report.id);
      const candidates = [...Object.entries(nutrients).map(([field_name, value]) => ({ field_name, value, confidence: value.confidence })), ...(tokens.length ? [{ field_name: "ingredients", value: tokens }] : [])];
      const engine = nutritionResult.status === "fulfilled" ? nutritionResult.value.engine : ingredientResult.status === "fulfilled" ? ingredientResult.value.engine : "rapidocr";
      void persistExtraction(file, barcode.trim() || null, report.id, { engine, mode: "label", status: "succeeded", result: { nutrition: nutrients, ingredients: tokens }, candidates }).then((persisted) => {
        if (token === request.current) labelReports.linkPersistence(report.id, persisted.id, Object.fromEntries(persisted.candidates.map((candidate) => [candidate.field_name, candidate.id])));
      }).catch(() => { if (token === request.current) labelReports.markPersistenceFailed(report.id); });
    });
  };

  const confirmReview = async () => {
    if (!reportId || reviewing) return;
    setReviewing(true);
    try {
      const report = labelReports.list().find((item) => item.id === reportId);
      if (!report?.serverRunId || report.persistenceState !== "persisted") throw new Error("This reading is not saved on your account yet. Retry the analysis first.");
      const entries: (readonly [string, unknown])[] = [...Object.entries(nutrition ?? {}), ...(report.serverCandidateIds.ingredients ? [["ingredients", ingredients] as const] : [])];
      const prepared = labelReports.prepareReviewKeys(report.id, entries.map(([name]) => name));
      await api.submitReviewBatch(report.serverRunId, entries.flatMap(([name, value]) => report.serverCandidateIds[name] ? [{ original_field_id: report.serverCandidateIds[name], value, idempotency_key: prepared.reviewRequestKeys[name] }] : []));
      labelReports.confirm(reportId, nutrition ?? {}, ingredients);
      setMessage("Your review is saved. The original reading is kept unchanged.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not save your review.");
    } finally { setReviewing(false); }
  };

  return (
    <>
      <div className="page-head"><span className="eyebrow">Scan</span><h1>Find a product from its pack</h1><p>Scan the barcode for an instant lookup, or upload a photo of the label when the product is not listed.</p></div>
      <div className="scan-layout">
        <section className="panel">
          <h2>Barcode</h2>
          <BarcodeScanner onFound={lookup} />
          <form className="inline-form" onSubmit={(event) => { event.preventDefault(); lookup(barcode); }}>
            <input value={barcode} onChange={(event) => setBarcode(event.target.value.replace(/\D/g, ""))} inputMode="numeric" placeholder="or type it, e.g. 8901058017687" aria-label="Barcode number" />
            <button className="primary-button">Find</button>
          </form>
        </section>
        <section className="panel">
          <h2>Label photo</h2>
          <input ref={input} hidden type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => { const next = event.target.files?.[0]; if (next) choose(next); }} />
          {auth.state.status !== "signedIn" ? (
            auth.state.status === "loading" ? <div className="auth-required" role="status">Checking your session…</div> : <div className="auth-required"><b>Sign in to read a label</b><p>Label photos are processed for you and kept private to your account.</p><Link className="primary-button" to="/login" state={{ from: location.pathname }}>Sign in or create an account</Link></div>
          ) : state === "idle" ? (
            <button type="button" className="dropzone" onClick={() => input.current?.click()}><Icon name="upload" size={28} /><b>Upload a nutrition or ingredient photo</b><small>JPEG, PNG or WebP. A close, sharp, well-lit shot works best.</small></button>
          ) : (
            <>
              <img className="scan-preview" src={preview ?? ""} alt="Selected product label" />
              <div className="actions">
                {state !== "analysing" && <button type="button" className="primary-button" onClick={analyse}>{state === "failed" ? "Retry" : "Analyse label"}</button>}
                {state !== "analysing" && <button type="button" className="ghost-button" onClick={() => input.current?.click()}>Replace photo</button>}
                {state === "analysing" && <span className="spinner" aria-label="Processing" />}
              </div>
            </>
          )}
          {message && <p className="scan-status" role="status">{message}</p>}
          {nutrition && Object.keys(nutrition).length > 0 && <table><thead><tr><th>Read from photo</th><th>Value</th></tr></thead><tbody>{Object.entries(nutrition).map(([name, value]) => <tr key={name}><th scope="row">{name.replace(/_/g, " ")}</th><td>{value.value} {value.unit ?? ""}</td></tr>)}</tbody></table>}
          {ingredients.length > 0 && <label className="field">Ingredient text read from the photo — correct it if needed<textarea value={ingredients.join(", ")} onChange={(event) => setIngredients(event.target.value.split(",").map((item) => item.trim()).filter(Boolean))} /></label>}
          {reportId && <div className="actions"><button type="button" className="primary-button" disabled={reviewing} onClick={() => void confirmReview()}>{reviewing ? "Saving…" : "Confirm label review"}</button><Link className="ghost-button" to={`/reports/${reportId}`}>View report</Link></div>}
        </section>
      </div>
    </>
  );
}

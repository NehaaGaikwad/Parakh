import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, Route, Routes, useLocation, useNavigate, useParams } from "react-router-dom";
import { api, type DiscoveryProduct } from "./api/client";
import { labelReports } from "./lib/labelReports";
import { loadMarks, recordMark, scopedKey } from "./lib/productMarks";
import { persistExtraction } from "./lib/scanPersistence";
import { ScansPage } from "./scans/ScansPage";
import { AccountPage } from "./account/AccountPage";
import { addSelection, canCompareMeasurements, removeSelection } from "./lib/comparison";
import { EVIDENCE_SOURCES } from "./lib/evidence";
import { persistedProduct } from "./lib/productPersistence";
import { canApplyUploadResult, canStartAnalysis, type UploadState } from "./lib/uploadState";
import { ProductImage } from "./components/ProductImage";
import { AuthPage } from "./auth/AuthPage";
import { useAuth } from "./auth/AuthContext";
import { productImageUrl } from "./lib/productImage";

type IconName = "home" | "scan" | "compare" | "saved" | "history" | "insights" | "search" | "bell" | "chevron" | "arrow" | "document";
const SAVED = "parakh-saved-products", HISTORY = "parakh-scan-history";
const nav = [{ icon: "home", label: "Home", path: "/" }, { icon: "scan", label: "Scan", path: "/scan" }, { icon: "compare", label: "Compare", path: "/compare" }, { icon: "saved", label: "Saved", path: "/saved" }, { icon: "history", label: "History", path: "/history" }, { icon: "insights", label: "Insights", path: "/insights" }] as { icon: IconName; label: string; path: string }[];
const getLocal = (key: string) => { try { return (JSON.parse(localStorage.getItem(scopedKey(key)) ?? "[]") as DiscoveryProduct[]).map((product) => persistedProduct({ ...product, nutrition: product.nutrition && !Array.isArray(product.nutrition) ? product.nutrition : null })); } catch { return []; } };
const saveLocal = (key: string, product: DiscoveryProduct, sync = true) => { localStorage.setItem(scopedKey(key), JSON.stringify([product, ...getLocal(key).filter((entry) => entry.barcode !== product.barcode)].slice(0, 30))); if (sync) recordMark(key, product); };
// Retained only for the dormant legacy comparison component below. Live product
// surfaces use ProductImage so they share URL validation and failure handling.
const productVisual = (_product?: DiscoveryProduct) => "/assets/branding/product-placeholder.svg";
const productImage = (product: DiscoveryProduct) => productImageUrl(product) ?? productVisual();

function Icon({ name, size = 18 }: { name: IconName; size?: number }) { const paths: Record<IconName, ReactNode> = { home: <><path d="m3 10 9-7 9 7v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" /><path d="M9 21v-6h6v6" /></>, scan: <><path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3" /><path d="M7 12h10M8 9v6m3-6v6m3-6v6m3-6v6" /></>, compare: <><path d="M7 4v16M17 4v16M3 8h8M13 16h8" /><path d="m9 6 2 2-2 2m6 4-2 2 2 2" /></>, saved: <path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1Z" />, history: <><path d="M3 12a9 9 0 1 0 3-6.7" /><path d="M3 4v5h5M12 7v5l3 2" /></>, insights: <><path d="M9 18h6M10 22h4M8.3 15.2A7 7 0 1 1 16 15c-1.1.7-1.7 1.8-1.8 3H10c0-1.2-.6-2.3-1.7-2.8Z" /></>, search: <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 4 4" /></>, bell: <><path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 22h4" /></>, chevron: <path d="m9 18 6-6-6-6" />, arrow: <><path d="M5 12h14" /><path d="m13 6 6 6-6 6" /></>, document: <><path d="M6 3h8l4 4v14H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" /><path d="M14 3v5h5M8 13h8M8 17h5" /></> }; return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>; }

function Header() { const navigate = useNavigate(); const [query, setQuery] = useState(""); const [results, setResults] = useState<DiscoveryProduct[]>([]); const [message, setMessage] = useState(""); const search = () => { if (query.trim().length < 2) return setMessage("Enter at least two characters."); setMessage("Searching India catalogue…"); void api.searchProducts(query.trim()).then(({ results: found }) => { setResults(found); setMessage(found.length ? "" : "No Indian catalogue match. Try scanning the label."); }).catch(() => setMessage("Product search is unavailable right now.")); }; return <header className="topbar"><div className="search-wrap"><form className="search-box" onSubmit={(event) => { event.preventDefault(); search(); }}><Icon name="search" size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search products, brands or ingredients..." /><button className="search-submit">Search</button></form>{(message || results.length > 0) && <div className="search-results">{message && <p>{message}</p>}{results.map((item) => <button key={item.barcode} onClick={() => navigate(`/products/${item.barcode}`)}><ProductImage product={item} className="search-result-image" /><span><b>{item.name}</b><small>{[item.brand, item.source_category].filter(Boolean).join(" · ")}</small></span><Icon name="arrow" size={15} /></button>)}{results.length > 0 && <small className="catalogue-note">India catalogue record · Not reviewed label facts.</small>}</div>}</div><div className="header-actions"><button className="icon-button" aria-label="Notifications"><Icon name="bell" /><i /></button><ProfileMenu /></div></header>; }

function ProfileMenu() {
  const auth = useAuth(); const navigate = useNavigate(); const [open, setOpen] = useState(false);
  if (auth.state.status !== "signedIn") return <Link className="sign-in-link" to="/login">Sign in</Link>;
  const { user } = auth.state;
  return <div className="profile-menu"><button type="button" className="profile" aria-haspopup="menu" aria-expanded={open} aria-label={`Account menu for ${user.email}`} onClick={() => setOpen((value) => !value)}><span>{user.email.charAt(0).toUpperCase()}</span><Icon name="chevron" size={12} /></button>{open && <div className="profile-popover" role="menu"><b>{user.email}</b><small>{user.role === "user" ? "Signed in" : `Signed in · ${user.role}`}</small><button type="button" role="menuitem" onClick={() => { setOpen(false); navigate("/scans"); }}>Your scans</button><button type="button" role="menuitem" onClick={() => { setOpen(false); navigate("/account"); }}>Account &amp; privacy</button><button type="button" role="menuitem" onClick={() => { setOpen(false); void auth.logout().finally(() => navigate("/")); }}>Sign out</button></div>}</div>;
}

function SignInPrompt({ loading }: { loading: boolean }) {
  const location = useLocation();
  if (loading) return <div className="auth-required" role="status">Checking your session…</div>;
  return <div className="auth-required"><b>Sign in to read a label</b><p>Label photos are processed for you and kept private to your account.</p><Link className="primary-button" to="/login" state={{ from: location.pathname }}>Sign in or create an account</Link></div>;
}

function Dashboard() { const navigate = useNavigate(); const [recent, setRecent] = useState<DiscoveryProduct[]>([]); const actions = [{ icon: "scan", title: "Barcode Scan", copy: "Scan any product label", path: "/scan" }, { icon: "compare", title: "Compare Products", copy: "See key differences", path: "/compare" }, { icon: "saved", title: "Saved Products", copy: "Your bookmarked items", path: "/saved" }, { icon: "history", title: "Scan History", copy: "Past scans and results", path: "/history" }] as { icon: IconName; title: string; copy: string; path: string }[]; useEffect(() => setRecent(getLocal(HISTORY).slice(0, 5)), []); return <><Header /><section className="hero-panel"><img className="hero-photo" src="/assets/food/hero-banner.webp" alt="Packaged foods" /><div className="hero-copy"><span className="eyebrow">Know what&apos;s inside</span><h1>Know what&apos;s inside<br />your food</h1><p>Ingredients, nutrition, additives and evidence — all in one place.</p><button className="primary-button" onClick={() => navigate("/scan")}><Icon name="scan" /> Scan a Label <Icon name="arrow" /></button></div></section><section className="quick-actions">{actions.map((action) => <button key={action.path} onClick={() => navigate(action.path)}><span className="quick-icon"><Icon name={action.icon} /></span><span className="quick-copy"><b>{action.title}</b><small>{action.copy}</small></span><Icon name="chevron" /></button>)}</section><div className="section-title"><h2>Today’s Insight</h2><button onClick={() => navigate("/insights")}>See all <Icon name="arrow" size={13} /></button></div><article className="insight-card"><span className="insight-icon"><Icon name="document" /></span><div><span className="eyebrow">Ingredient focus</span><h3>Ultra-processed ingredients: what to know</h3><p>Many packaged foods use multiple additives, refined ingredients and processing steps. We explain what’s in the label, why it’s used and what the evidence says.</p></div><img className="insight-photo" src="/assets/insights/ingredients.webp" alt="Ingredient jar" /></article><div className="section-title"><h2>Recent Scans</h2><button onClick={() => navigate("/history")}>See all <Icon name="arrow" size={13} /></button></div>{recent.length ? <section className="scan-grid">{recent.map((product) => <button className="scan-card" key={product.barcode} onClick={() => navigate(`/products/${product.barcode}`)}><div className="product-art"><ProductImage product={product} /></div><b>{product.name}</b><small>{product.brand ?? "View product"} <Icon name="chevron" size={12} /></small></button>)}</section> : <div className="empty-state">Your recent scans will appear here.</div>}</>; }

type BarcodeCandidate = { rawValue: string };
type BarcodeDetectorConstructor = new (options?: { formats?: string[] }) => { detect(source: ImageBitmapSource): Promise<BarcodeCandidate[]> };

function RemovedLegacyScanPage() {
  const navigate = useNavigate();
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const scanner = useRef<number | null>(null);
  const findingProduct = useRef(false);
  const [barcode, setBarcode] = useState("");
  const [preview, setPreview] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [analysing, setAnalysing] = useState(false);
  const [cameraActive, setCameraActive] = useState(false);
  const [message, setMessage] = useState("Use the camera, upload a barcode image, or enter a barcode manually.");
  const [nutrition, setNutrition] = useState<Record<string, { value: number; unit: string | null; raw: string; confidence: number }> | null>(null);
  const [ingredients, setIngredients] = useState<string[]>([]);
  const [reportId, setReportId] = useState<string | null>(null);
  const [reviewSaved, setReviewSaved] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const uploadInFlight = useRef(false);
  const uploadedFile = useRef<File | null>(null);
  const additiveCodes = Array.from(new Set(ingredients.flatMap((entry) => Array.from(entry.matchAll(/\b(?:E|INS)\s?\d{3,4}[a-z]?\b/gi), (match) => match[0].toUpperCase()))));

  useEffect(() => {
    const options = document.querySelector(".scan-options");
    const uploadInput = options?.querySelector<HTMLInputElement>(".upload-tile input[type=file]");
    if (!options || !uploadInput) return;
    const actions = document.createElement("div");
    actions.className = "upload-actions";
    actions.hidden = true;
    const status = document.createElement("span");
    const retry = document.createElement("button");
    retry.type = "button";
    retry.textContent = "Retry";
    retry.onclick = () => { if (uploadedFile.current && !uploadInFlight.current) upload(uploadedFile.current); };
    const replace = document.createElement("button");
    replace.type = "button";
    replace.textContent = "Replace image";
    replace.onclick = () => uploadInput.click();
    actions.append(status, retry, replace);
    options.prepend(actions);
    const observer = new MutationObserver(() => {
      const hasPreview = Boolean(options.querySelector(".scan-preview"));
      actions.hidden = !hasPreview;
      status.textContent = uploadInFlight.current ? "Analysing image…" : "Image selected";
      retry.disabled = uploadInFlight.current;
    });
    observer.observe(options, { childList: true, subtree: true });
    return () => { observer.disconnect(); actions.remove(); };
  }, []);

  const stopCamera = () => {
    if (scanner.current !== null) window.clearInterval(scanner.current);
    scanner.current = null;
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    if (video.current) video.current.srcObject = null;
    setCameraActive(false);
  };

  useEffect(() => () => stopCamera(), []);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const lookup = (value = barcode) => {
    const normalized = value.trim();
    if (!normalized || findingProduct.current) return;
    findingProduct.current = true;
    setMessage("Looking up product…");
    void api.findProductByBarcode(normalized).then((product) => {
      saveLocal(HISTORY, product);
      navigate(`/products/${product.barcode}`);
    }).catch(() => {
      setMessage("Not found in the India catalogue. Try a clear label image or search by name.");
    }).finally(() => { findingProduct.current = false; });
  };

  const startCamera = async () => {
    const Detector = (window as typeof window & { BarcodeDetector?: BarcodeDetectorConstructor }).BarcodeDetector;
    if (!navigator.mediaDevices?.getUserMedia) {
      setMessage("Camera access is not supported here. Upload an image or enter a barcode.");
      return;
    }
    try {
      stopCamera();
      const activeStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } } });
      stream.current = activeStream;
      if (video.current) {
        video.current.srcObject = activeStream;
        await video.current.play();
      }
      setCameraActive(true);
      if (!Detector) {
        setMessage("Camera is ready. Barcode detection is unavailable in this browser, so enter the number below.");
        return;
      }
      const detector = new Detector({ formats: ["ean_13", "ean_8", "upc_a", "upc_e", "code_128", "code_39", "qr_code"] });
      setMessage("Camera is ready. Hold the barcode inside the frame.");
      scanner.current = window.setInterval(() => {
        const currentVideo = video.current;
        if (!currentVideo || currentVideo.readyState < HTMLMediaElement.HAVE_CURRENT_DATA || findingProduct.current) return;
        void detector.detect(currentVideo).then((codes) => {
          const detected = codes[0]?.rawValue?.trim();
          if (!detected) return;
          setBarcode(detected);
          stopCamera();
          lookup(detected);
        }).catch(() => undefined);
      }, 450);
    } catch {
      stopCamera();
      setMessage("Camera unavailable. Allow camera access, upload an image, or enter a barcode.");
    }
  };

  const detectImageBarcode = async (file: File) => {
    const Detector = (window as typeof window & { BarcodeDetector?: BarcodeDetectorConstructor }).BarcodeDetector;
    if (!Detector || !window.createImageBitmap) return null;
    const bitmap = await window.createImageBitmap(file);
    try {
      return (await new Detector({ formats: ["ean_13", "ean_8", "upc_a", "upc_e", "code_128", "code_39", "qr_code"] }).detect(bitmap))[0]?.rawValue?.trim() || null;
    } catch {
      return null;
    } finally {
      bitmap.close();
    }
  };

  const upload = (file: File) => {
    if (uploadInFlight.current) return;
    uploadInFlight.current = true;
    uploadedFile.current = file;
    setSelectedFile(file);
    setAnalysing(true);
    setPreview(URL.createObjectURL(file));
    setNutrition(null);
    setIngredients([]);
    setReportId(null);
    setReviewSaved(false);
    setMessage("Reading label candidates…");
    void Promise.allSettled([api.extractNutrition(file), api.extractIngredients(file), detectImageBarcode(file)]).then((results) => {
      const [nutritionResult, ingredientResult, barcodeResult] = results;
      if (nutritionResult.status === "fulfilled") setNutrition(nutritionResult.value.nutrients);
      if (ingredientResult.status === "fulfilled") setIngredients(ingredientResult.value.tokens);
      const detectedBarcode = barcodeResult.status === "fulfilled" ? barcodeResult.value : null;
      if (detectedBarcode) setBarcode(detectedBarcode);
      const extractionCount = Number(nutritionResult.status === "fulfilled") + Number(ingredientResult.status === "fulfilled");
      if (extractionCount === 0) {
        const firstError = nutritionResult.status === "rejected" ? nutritionResult.reason : ingredientResult.status === "rejected" ? ingredientResult.reason : null;
        setMessage(firstError instanceof Error ? firstError.message : "We could not read this image. Try a close, sharp label photo.");
      } else if (detectedBarcode) {
        setMessage("Barcode detected. OCR results below are candidates—check them against the package, then find the product.");
      } else if (extractionCount === 1) {
        setMessage("Part of the label was read. For better results, upload a close, sharp photo of the ingredients or nutrition panel.");
      } else {
        setMessage("OCR candidates extracted. Review them against the package before relying on them.");
      }
      if (extractionCount > 0) {
        const report = labelReports.saveExtraction({
          barcode: (detectedBarcode ?? barcode.trim()) || null,
          originalNutrition: nutritionResult.status === "fulfilled" ? nutritionResult.value.nutrients : {},
          originalIngredients: ingredientResult.status === "fulfilled" ? ingredientResult.value.tokens : [],
        });
        setReportId(report.id);
        const extractedNutrition = nutritionResult.status === "fulfilled" ? nutritionResult.value.nutrients : {};
        const extractedIngredients = ingredientResult.status === "fulfilled" ? ingredientResult.value.tokens : [];
        const candidates = [
          ...Object.entries(extractedNutrition).map(([field_name, value]) => ({ field_name, value, confidence: value.confidence })),
          ...(extractedIngredients.length ? [{ field_name: "ingredients", value: extractedIngredients }] : []),
        ];
        void persistExtraction(file, (detectedBarcode ?? barcode.trim()) || null, report.id, { engine: nutritionResult.status === "fulfilled" ? nutritionResult.value.engine : ingredientResult.status === "fulfilled" ? ingredientResult.value.engine : "rapidocr", mode: "label", status: "succeeded", result: { nutrition: extractedNutrition, ingredients: extractedIngredients }, candidates }).then((persisted) => {
          labelReports.linkPersistence(report.id, persisted.id, Object.fromEntries(persisted.candidates.map((candidate) => [candidate.field_name, candidate.id])));
          setMessage(persisted.imageStored ? "OCR candidates saved to the review service, and your label photo is stored privately on your account. Confirm them against the package before relying on them." : "OCR candidates saved to the review service (the photo itself could not be stored). Confirm them against the package before relying on them.");
        }).catch((error: Error) => { labelReports.markPersistenceFailed(report.id); setMessage(`${error.message} Your extraction remains a local draft; it has not been saved to the review service.`); });
      }
    }).finally(() => { uploadInFlight.current = false; setAnalysing(false); });
  };

  const confirmReview = async () => {
    if (!reportId || reviewing) return;
    setReviewing(true);
    try {
      const report = labelReports.list().find((item) => item.id === reportId);
      if (!report?.serverRunId || report.persistenceState !== "persisted") throw new Error("This extraction has not been saved to the review service. Retry the upload before confirming it.");
      const entries = [
        ...Object.entries(nutrition ?? {}).map(([fieldName, value]) => [fieldName, value] as const),
        ...(report.serverCandidateIds.ingredients ? [["ingredients", ingredients] as const] : []),
      ];
      const prepared = labelReports.prepareReviewKeys(report.id, entries.map(([fieldName]) => fieldName));
      await api.submitReviewBatch(report.serverRunId, entries.flatMap(([fieldName, value]) => {
        const fieldId = report.serverCandidateIds[fieldName];
        return fieldId ? [{ original_field_id: fieldId, value, idempotency_key: prepared.reviewRequestKeys[fieldName] }] : [];
      }));
      labelReports.confirm(reportId, nutrition ?? {}, ingredients);
      setReviewSaved(true);
      setMessage("Label review saved to the review service. The original OCR extraction remains unchanged.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not save the label review.");
    } finally { setReviewing(false); }
  };

  return <section className="scan-page"><span className="eyebrow">Barcode & label scan</span><h1>Find a product from its pack</h1><p>India catalogue first, with nutrition and ingredient candidates shown for review from your uploaded label image.</p><div className="scan-layout"><div className="camera-panel"><video ref={video} autoPlay muted playsInline /><div className="scan-frame">{cameraActive ? "Hold barcode inside frame" : "Start camera to scan"}</div><button className="primary-button" onClick={() => void startCamera()}><Icon name="scan" /> {cameraActive ? "Restart camera" : "Start camera"}</button></div><div className="scan-options"><label className="upload-tile"><input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" onChange={(event) => { const file = event.target.files?.[0]; if (file) upload(file); }} />Upload nutrition or pack image</label>{preview && <img className="scan-preview" src={preview} alt="Selected product label" />}{nutrition && <div className="nutrition-candidates"><b>Extracted nutrition candidates — review against label</b>{Object.entries(nutrition).map(([key, value]) => <span key={key}>{key.replace(/_/g, " ")}: <strong>{value.value} {value.unit ?? ""}</strong></span>)}</div>}{ingredients.length > 0 && <><div className="ingredient-candidates"><b>OCR ingredient text — unreviewed</b><textarea value={ingredients.join(", ")} onChange={(event) => setIngredients(event.target.value.split(",").map((item) => item.trim()).filter(Boolean))} /><small>Correct this text before using it as a label statement.</small></div><section className="ingredient-review"><b>Ingredient review</b><p>These are OCR candidates, grouped to make label checking easier.</p><div className="ingredient-chips">{ingredients.slice(0, 18).map((ingredient, index) => <span key={`${ingredient}-${index}`}>{ingredient}</span>)}</div>{additiveCodes.length > 0 && <div className="additive-detected"><strong>Detected additive codes</strong><span>{additiveCodes.join(" · ")}</span><small>Presence detected from OCR only. Regulatory context needs a verified source.</small></div>}</section></>}{reportId && <div className="review-actions"><button type="button" className="save-product" onClick={confirmReview}>{reviewSaved ? "Review saved" : "Confirm label review"}</button><button type="button" className="report-link" onClick={() => navigate(`/reports/${reportId}`)}>View report <Icon name="arrow" size={14} /></button><small>Confirmation stores reviewed values separately; the original OCR remains unchanged.</small></div>}<form className="barcode-form" onSubmit={(event) => { event.preventDefault(); lookup(); }}><label>Barcode number</label><div><input value={barcode} onChange={(event) => setBarcode(event.target.value)} inputMode="numeric" placeholder="e.g. 8901058017687" /><button>Find product</button></div></form><p className="scan-status">{message}</p></div></div></section>;
}

function ScanPage() {
  const navigate = useNavigate();
  const auth = useAuth();
  const input = useRef<HTMLInputElement>(null);
  const request = useRef(0);
  const [barcode, setBarcode] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [state, setState] = useState<UploadState>("idle");
  const [message, setMessage] = useState("Choose a clear photo of the nutrition or ingredient panel.");
  const [nutrition, setNutrition] = useState<Record<string, { value: number; unit: string | null; raw: string; confidence: number }> | null>(null);
  const [ingredients, setIngredients] = useState<string[]>([]);
  const [reportId, setReportId] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState(false);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const choose = (next: File) => {
    request.current += 1;
    const url = URL.createObjectURL(next);
    setPreview((current) => { if (current) URL.revokeObjectURL(current); return url; });
    setFile(next); setState("selected"); setNutrition(null); setIngredients([]); setReportId(null);
    setMessage("Image selected. Start label analysis when ready.");
    if (input.current) input.current.value = "";
  };
  const analyse = () => {
    if (!canStartAnalysis(state, Boolean(file)) || !file) return;
    const token = request.current + 1; request.current = token; setState("analysing"); setMessage("Analysing label…");
    void Promise.allSettled([api.extractNutrition(file), api.extractIngredients(file)]).then((results) => {
      if (!canApplyUploadResult(request.current, token)) return;
      const [nutritionResult, ingredientResult] = results;
      const nutrients = nutritionResult.status === "fulfilled" ? nutritionResult.value.nutrients : {};
      const tokens = ingredientResult.status === "fulfilled" ? ingredientResult.value.tokens : [];
      const count = Number(nutritionResult.status === "fulfilled") + Number(ingredientResult.status === "fulfilled");
      setNutrition(nutrients); setIngredients(tokens);
      if (!count) {
        const reason = nutritionResult.status === "rejected" ? nutritionResult.reason : ingredientResult.status === "rejected" ? ingredientResult.reason : null;
        setState("failed"); setMessage(reason instanceof Error ? reason.message : "We could not read this image. Try a sharp, well-lit label photo."); return;
      }
      setState("completed"); setMessage(count === 2 ? "Analysis complete. Check every candidate against the package." : "Analysis completed with partial results. Check the package before relying on them.");
      const report = labelReports.saveExtraction({ barcode: barcode.trim() || null, originalNutrition: nutrients, originalIngredients: tokens });
      setReportId(report.id);
      const candidates = [...Object.entries(nutrients).map(([field_name, value]) => ({ field_name, value, confidence: value.confidence })), ...(tokens.length ? [{ field_name: "ingredients", value: tokens }] : [])];
      void persistExtraction(file, barcode.trim() || null, report.id, { engine: nutritionResult.status === "fulfilled" ? nutritionResult.value.engine : ingredientResult.status === "fulfilled" ? ingredientResult.value.engine : "rapidocr", mode: "label", status: "succeeded", result: { nutrition: nutrients, ingredients: tokens }, candidates }).then((persisted) => {
        if (token === request.current) labelReports.linkPersistence(report.id, persisted.id, Object.fromEntries(persisted.candidates.map((candidate) => [candidate.field_name, candidate.id])));
      }).catch(() => { if (token === request.current) labelReports.markPersistenceFailed(report.id); });
    });
  };
  const replace = () => { request.current += 1; setFile(null); setPreview((current) => { if (current) URL.revokeObjectURL(current); return null; }); setState("idle"); setNutrition(null); setIngredients([]); setReportId(null); setMessage("Choose a clear photo of the nutrition or ingredient panel."); input.current?.click(); };
  const lookup = () => { const value = barcode.trim(); if (!value) return; setMessage("Looking up product…"); void api.findProductByBarcode(value).then((product) => { saveLocal(HISTORY, product); navigate(`/products/${product.barcode}`); }).catch((error: Error) => setMessage(error.message)); };
  const confirmReview = async () => { if (!reportId || reviewing) return; setReviewing(true); try { const report = labelReports.list().find((item) => item.id === reportId); if (!report?.serverRunId || report.persistenceState !== "persisted") throw new Error("This extraction is not yet saved to the review service. Retry analysis first."); const entries = [...Object.entries(nutrition ?? {}), ...(report.serverCandidateIds.ingredients ? [["ingredients", ingredients] as const] : [])]; const prepared = labelReports.prepareReviewKeys(report.id, entries.map(([key]) => key)); await api.submitReviewBatch(report.serverRunId, entries.flatMap(([key, value]) => report.serverCandidateIds[key] ? [{ original_field_id: report.serverCandidateIds[key], value, idempotency_key: prepared.reviewRequestKeys[key] }] : [])); labelReports.confirm(reportId, nutrition ?? {}, ingredients); setMessage("Label review saved. The original OCR extraction is retained."); } catch (error) { setMessage(error instanceof Error ? error.message : "Could not save the label review."); } finally { setReviewing(false); } };
  return <section className="scan-page"><span className="eyebrow">Barcode & label scan</span><h1>Find a product from its pack</h1><p>India-first discovery and reviewable OCR candidates.</p><div className="scan-layout"><div className="camera-panel"><div className="scan-frame">Enter a barcode below, or upload a label image.</div></div><div className="scan-options"><input ref={input} className="sr-only" type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => { const next = event.target.files?.[0]; if (next) choose(next); }} />{state === "idle" ? (auth.state.status === "signedIn" ? <button type="button" className="upload-tile" onClick={() => input.current?.click()}>Upload nutrition or pack image</button> : <SignInPrompt loading={auth.state.status === "loading"} />) : <><img className="scan-preview" src={preview ?? ""} alt="Selected product label" /><div className="upload-actions" aria-live="polite"><b>{state === "analysing" ? "Analysing label…" : state === "completed" ? "Analysis complete" : state === "failed" ? "Analysis failed" : "Image selected"}</b>{state === "analysing" && <span className="processing-dot" aria-label="Processing" />}{state !== "analysing" && <><button type="button" onClick={analyse}>{state === "failed" ? "Retry" : "Analyse label"}</button><button type="button" onClick={replace}>Replace image</button></>}</div></>}{nutrition && <div className="nutrition-candidates"><b>Extracted nutrition candidates — review against label</b>{Object.entries(nutrition).map(([key, value]) => <span key={key}>{key.replace(/_/g, " ")}: <strong>{value.value} {value.unit ?? ""}</strong></span>)}</div>}{ingredients.length > 0 && <div className="ingredient-candidates"><b>OCR ingredient text — unreviewed</b><textarea value={ingredients.join(", ")} onChange={(event) => setIngredients(event.target.value.split(",").map((item) => item.trim()).filter(Boolean))} /></div>}{reportId && <div className="review-actions"><button type="button" className="save-product" disabled={reviewing} onClick={confirmReview}>{reviewing ? "Saving review…" : "Confirm label review"}</button><button type="button" className="report-link" onClick={() => navigate(`/reports/${reportId}`)}>View report <Icon name="arrow" size={14} /></button></div>}<form className="barcode-form" onSubmit={(event) => { event.preventDefault(); lookup(); }}><label>Barcode number</label><div><input value={barcode} onChange={(event) => setBarcode(event.target.value)} inputMode="numeric" placeholder="e.g. 8901058017687" /><button>Find product</button></div></form><p className="scan-status" role="status">{message}</p></div></div></section>;
}

function ProductPage() {
  const { barcode = "" } = useParams();
  const [product, setProduct] = useState<DiscoveryProduct | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { void api.findProductByBarcode(barcode).then((found) => { setProduct(found); saveLocal(HISTORY, found); }).catch((reason: Error) => setError(reason.message)); }, [barcode]);
  if (error) return <Empty title="Product unavailable" message={error} />;
  if (!product) return <Empty title="Loading product…" message="" />;
  const nutritionNames: Record<string, string> = { energyKcal100g: "Energy", energy_kcal_100g: "Energy", sugars100g: "Sugars", sugars_100g: "Sugars", salt100g: "Salt", salt_100g: "Salt", saturatedFat100g: "Saturated fat", saturated_fat_100g: "Saturated fat", fiber100g: "Fibre", fiber_100g: "Fibre", proteins100g: "Protein", proteins_100g: "Protein" };
  const nutritionUnit = (key: string) => key.toLowerCase().includes("energy") ? "kcal" : "g";
  return <article className="product-page"><ProductImage product={product} className="catalogue-product-visual" alt={`${product.name} product image`} /><span className="eyebrow">India catalogue</span><h1>{product.name}</h1><p className="product-subtitle">{[product.brand, product.source_category].filter(Boolean).join(" · ") || "Catalogue record"}</p><button className="save-product" onClick={() => saveLocal(SAVED, product)}>Save product</button><dl><div><dt>Barcode</dt><dd>{product.barcode}</dd></div><div><dt>Review status</dt><dd>Not evaluated</dd></div><div><dt>Source</dt><dd>Open Food Facts</dd></div><div><dt>Retrieved</dt><dd>{new Date(product.source.retrieved_at).toLocaleDateString()}</dd></div></dl>{product.nutrition && Object.keys(product.nutrition).length > 0 && <section className="catalogue-facts"><h2>Catalogue nutrition values</h2><p>Per 100 g where supplied by the catalogue. Review against the product pack.</p><div>{Object.entries(product.nutrition).map(([key, value]) => <span key={key}><small>{nutritionNames[key] ?? key}</small><b>{value} {nutritionUnit(key)}</b></span>)}</div></section>}{product.ingredients.length > 0 && <section className="catalogue-ingredients"><h2>Catalogue ingredient text</h2><p>{product.ingredients.join(" · ")}</p></section>}<p className="product-disclaimer">Catalogue discovery record only. Parakh has not reviewed it against the product label.</p></article>;
}

function Collection({ kind }: { kind: "saved" | "history" }) { const navigate = useNavigate(); const key = kind === "saved" ? SAVED : HISTORY; const attemptsKey = `${key}-image-lookups`; const [products, setProducts] = useState<DiscoveryProduct[]>([]); useEffect(() => { let active = true; let initial = getLocal(key); setProducts(initial); const attempts = (() => { try { return JSON.parse(localStorage.getItem(attemptsKey) ?? "{}") as Record<string, number>; } catch { return {}; } })(); void (async () => { const remote = await loadMarks(kind); if (remote) { initial = remote; if (active) setProducts(remote); } const refreshed: DiscoveryProduct[] = []; for (const product of initial) { const attemptedRecently = product.barcode && Date.now() - (attempts[product.barcode] ?? 0) < 86_400_000; if (product.image_url || !product.barcode || attemptedRecently) { refreshed.push(product); continue; } try { const found = await api.findProductByBarcode(product.barcode); refreshed.push(found); attempts[product.barcode] = found.image_url ? Date.now() : Date.now() - 82_800_000; } catch { refreshed.push(product); attempts[product.barcode] = Date.now() - 86_100_000; } localStorage.setItem(attemptsKey, JSON.stringify(attempts)); await new Promise((resolve) => window.setTimeout(resolve, 1100)); } if (!active) return; refreshed.forEach((product) => saveLocal(key, product, false)); setProducts(refreshed); })(); return () => { active = false; }; }, [attemptsKey, key]); return <section className="collection-page"><span className="eyebrow">Your device</span><h1>{kind === "saved" ? "Saved products" : "Scan history"}</h1><p>Stored only in this browser.</p>{products.length ? <div className="collection-grid">{products.map((item) => <button key={item.barcode} onClick={() => navigate(`/products/${item.barcode}`)}><ProductImage product={item} /><b>{item.name}</b><small>{[item.brand, item.source_category].filter(Boolean).join(" · ")}</small><Icon name="arrow" /></button>)}</div> : <div className="empty-state">No products here yet. Search or scan a barcode to begin.</div>}</section>; }
function LabelReportPage() {
  const { reportId = "" } = useParams();
  const navigate = useNavigate();
  const report = labelReports.list().find((item) => item.id === reportId);
  if (!report) return <Empty title="Label report unavailable" message="This report is stored only in this browser and may have been cleared." />;
  const nutrition = report.reviewedNutrition ?? report.originalNutrition;
  const ingredients = report.reviewedIngredients ?? report.originalIngredients;
  const values = Object.entries(nutrition);
  return <article className="product-page label-report"><span className="eyebrow">Saved label report</span><h1>OCR extraction review</h1><p className="product-subtitle">Saved {new Date(report.createdAt).toLocaleString()} · {report.state} · private to this browser</p>{report.barcode && <button className="save-product" onClick={() => navigate(`/products/${report.barcode}`)}>Find matched product</button>}<section className="catalogue-facts"><h2>Nutrition candidates</h2><p>{values.length ? "Extracted from the uploaded image. Check values against the package." : "No nutrition values were found in this image."}</p>{values.length > 0 && <div>{values.map(([key, value]) => <span key={key}><small>{key.replace(/_/g, " ")}</small><b>{value.value} {value.unit ?? ""}</b></span>)}</div>}</section><section className="catalogue-ingredients"><h2>Ingredient candidates</h2><p>{ingredients.length ? ingredients.join(" · ") : "No readable ingredient text was found. Try a closer image of the ingredient panel."}</p></section><p className="product-disclaimer">This is an OCR candidate report, not a verified product record or nutrition assessment.</p></article>;
}

function RemovedLegacyComparePageOne() {
  const [products, setProducts] = useState<DiscoveryProduct[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<DiscoveryProduct[]>([]);
  const [searchMessage, setSearchMessage] = useState("");
  useEffect(() => setProducts([...getLocal(HISTORY), ...getLocal(SAVED)].filter((item, i, all) => all.findIndex((x) => x.barcode === item.barcode) === i)), []);
  const pair = products.filter((item) => selected.includes(item.barcode ?? ""));
  const nutritionNames: Record<string, string> = { energy: "Energy", protein: "Protein", carbohydrates: "Total carbohydrates", sugars: "Total sugars", added_sugars: "Added sugars", fat: "Total fat", saturated_fat: "Saturated fat", trans_fat: "Trans fat", fiber: "Dietary fibre", sodium: "Sodium", salt: "Salt" };
  const observations = (product: DiscoveryProduct) => new Map((product.nutrition_observations ?? []).filter((item) => item.value !== null).map((item) => [item.nutrient_id, item]));
  const nutritionKeys = pair.length === 2 ? Object.keys(nutritionNames).filter((key) => observations(pair[0]).has(key) || observations(pair[1]).has(key)) : [];
  const nutritionValue = (product: DiscoveryProduct, key: string) => { const value = observations(product).get(key); return value ? `${value.value} ${value.unit ?? ""} (${value.basis.replace("per_", "per ")})` : "Not supplied"; };
  const compatibleBasis = (key: string) => { const first = observations(pair[0]).get(key); const second = observations(pair[1]).get(key); return !first || !second || first.basis === second.basis; };
  const addToCompare = (product: DiscoveryProduct) => {
    if (!product.barcode) return;
    setProducts((current) => current.some((item) => item.barcode === product.barcode) ? current : [...current, product]);
    setSelected((current) => current.includes(product.barcode!) ? current : current.length < 2 ? [...current, product.barcode!] : current);
    if (selected.length >= 2 && !selected.includes(product.barcode)) setSearchMessage("Remove one selected product before adding another.");
  };
  const removeFromCompare = (barcode: string) => setSelected((current) => removeSelection(current, barcode));
  const search = () => {
    if (query.trim().length < 2) return setSearchMessage("Enter at least two characters.");
    setSearchMessage("Searching the India catalogue…");
    void api.searchProducts(query.trim()).then(({ results }) => { setMatches(results); setSearchMessage(results.length ? "Choose a product to add to comparison." : "No matching catalogue records found."); }).catch(() => setSearchMessage("Product search is unavailable right now."));
  };
  return <section className="collection-page"><span className="eyebrow">Compare products</span><h1>Compare catalogue records</h1><p>Select up to two products. Fields are not label reviewed.</p><form className="compare-search" onSubmit={(event) => { event.preventDefault(); search(); }}><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by product, brand or ingredient" /><button>Search</button></form>{searchMessage && <p className="compare-search-message">{searchMessage}</p>}{matches.length > 0 && <div className="compare-matches">{matches.map((item) => <button type="button" key={item.barcode} onClick={() => addToCompare(item)}><span><b>{item.name}</b><small>{[item.brand, item.source_category].filter(Boolean).join(" · ")}</small></span><em>Add</em></button>)}</div>}{products.length ? <>{products.map((item) => <label className="compare-choice" key={item.barcode}><input type="checkbox" checked={selected.includes(item.barcode ?? "")} onChange={() => setSelected((all) => all.includes(item.barcode ?? "") ? all.filter((x) => x !== item.barcode) : all.length < 2 ? [...all, item.barcode ?? ""] : all)} />{item.name}</label>)}{pair.length === 2 && <div className="compare-table"><div><b>Field</b><b>{pair[0].name}</b><b>{pair[1].name}</b></div><div><span>Brand</span><span>{pair[0].brand ?? "Not supplied"}</span><span>{pair[1].brand ?? "Not supplied"}</span></div><div><span>Category</span><span>{pair[0].source_category ?? "Not supplied"}</span><span>{pair[1].source_category ?? "Not supplied"}</span></div>{nutritionKeys.map((key) => <div key={key}><span>{nutritionNames[key] ?? key} <small>per 100 g</small></span><span>{nutritionValue(pair[0], key)}</span><span>{nutritionValue(pair[1], key)}</span></div>)}</div>}</> : <div className="empty-state">Search for two products above, or scan a product to begin.</div>}</section>;
}
type Insight = { id: string; topic: "Labels" | "Nutrition" | "Ingredients"; title: string; summary: string; source: string; sourceLabel: string; updated: string; image: string };

function LegacyComparisonRow({ label, first, second, note }: { label: string; first: string; second: string; note?: string }) { return <div><span>{label}{note && <small>{note}</small>}</span><span>{first}</span><span>{second}</span></div>; }

function RemovedLegacyComparePageTwo() {
  const [products, setProducts] = useState<DiscoveryProduct[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<DiscoveryProduct[]>([]);
  const [message, setMessage] = useState("");
  const names: Record<string, string> = { energy: "Energy", protein: "Protein", carbohydrates: "Total carbohydrates", sugars: "Total sugars", added_sugars: "Added sugars", fat: "Total fat", saturated_fat: "Saturated fat", trans_fat: "Trans fat", fiber: "Dietary fibre", sodium: "Sodium", salt: "Salt" };
  useEffect(() => setProducts([...getLocal(HISTORY), ...getLocal(SAVED)].filter((item, index, all) => item.barcode && all.findIndex((other) => other.barcode === item.barcode) === index)), []);
  const pair = products.filter((item) => selected.includes(item.barcode ?? ""));
  const observations = (product: DiscoveryProduct) => new Map((product.nutrition_observations ?? []).filter((item) => item.value !== null).map((item) => [item.nutrient_id, item]));
  const keys = pair.length === 2 ? Object.keys(names).filter((key) => observations(pair[0]).has(key) || observations(pair[1]).has(key)) : [];
  const select = (product: DiscoveryProduct) => {
    if (!product.barcode) return;
    if (selected.includes(product.barcode)) return setMessage("That product is already selected.");
    if (selected.length === 2) return setMessage("Remove one selected product before adding another.");
    setProducts((current) => current.some((item) => item.barcode === product.barcode) ? current : [...current, product]);
    setSelected((current) => addSelection(current, product.barcode!));
    setMessage("");
  };
  const search = () => {
    if (query.trim().length < 2) return setMessage("Enter at least two characters.");
    setMessage("Searching the India-first catalogue…");
    void api.searchProducts(query.trim()).then(({ results }) => { setMatches(results); setMessage(results.length ? "Choose a product to compare." : "No catalogue records found."); }).catch(() => setMessage("Product search is unavailable right now."));
  };
  const value = (product: DiscoveryProduct, key: string) => { const item = observations(product).get(key); return item ? `${item.value} ${item.unit ?? ""} (${item.basis.replace("per_", "per ")})` : "Not supplied"; };
  return <section className="collection-page"><span className="eyebrow">Compare products</span><h1>Compare catalogue records</h1><p>Select up to two products. Nutrition is only directly comparable when the basis matches.</p><form className="compare-search" onSubmit={(event) => { event.preventDefault(); search(); }}><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by product, brand or ingredient" /><button>Search</button></form>{message && <p className="compare-search-message">{message}</p>}{matches.length > 0 && <div className="compare-matches">{matches.map((item) => <button type="button" key={item.barcode} disabled={selected.includes(item.barcode ?? "")} onClick={() => select(item)}><span><b>{item.name}</b><small>{[item.brand, item.source_category].filter(Boolean).join(" · ")}</small></span><em>{selected.includes(item.barcode ?? "") ? "Added" : "Add"}</em></button>)}</div>}{products.length > 0 && <div className="compare-selected">{products.map((item) => <article key={item.barcode}><img src={productImage(item)} onError={(event) => { event.currentTarget.onerror = null; event.currentTarget.src = productVisual(item); }} alt="" /><div><b>{item.name}</b><small>{[item.brand, item.source_category].filter(Boolean).join(" · ") || "Catalogue record"}</small></div><button type="button" onClick={() => selected.includes(item.barcode ?? "") ? setSelected((current) => current.filter((barcode) => barcode !== item.barcode)) : select(item)}>{selected.includes(item.barcode ?? "") ? "Remove" : "Select"}</button></article>)}</div>}{pair.length === 2 && <div className="compare-table"><div><b>Field</b><b>{pair[0].name}</b><b>{pair[1].name}</b></div><div><span>Ingredients</span><span>{pair[0].ingredients.length ? pair[0].ingredients.join(" · ") : "Not supplied"}</span><span>{pair[1].ingredients.length ? pair[1].ingredients.join(" · ") : "Not supplied"}</span></div><div><span>Allergens</span><span>{pair[0].allergens?.length ? pair[0].allergens.join(", ") : "Not supplied"}</span><span>{pair[1].allergens?.length ? pair[1].allergens.join(", ") : "Not supplied"}</span></div>{keys.map((key) => { const first = observations(pair[0]).get(key); const second = observations(pair[1]).get(key); const compatible = !first || !second || first.basis === second.basis; return <div key={key}><span>{names[key]} {!compatible && <small>Different bases — do not compare directly</small>}</span><span>{value(pair[0], key)}</span><span>{value(pair[1], key)}</span></div>; })}</div>}</section>;
}
function ComparisonRow({ label, left, right, note }: { label: string; left: string; right: string; note?: string }) { return <div><span>{label}{note && <small>{note}</small>}</span><span>{left}</span><span>{right}</span></div>; }

function ComparePage() {
  const [products, setProducts] = useState<DiscoveryProduct[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<DiscoveryProduct[]>([]);
  const [message, setMessage] = useState("");
  const labels: Record<string, string> = { energy: "Energy", protein: "Protein", carbohydrates: "Total carbohydrates", sugars: "Total sugars", added_sugars: "Added sugars", fat: "Total fat", saturated_fat: "Saturated fat", trans_fat: "Trans fat", fiber: "Dietary fibre", sodium: "Sodium", salt: "Salt" };
  useEffect(() => setProducts([...getLocal(HISTORY), ...getLocal(SAVED)].filter((product, index, all) => Boolean(product.barcode) && all.findIndex((other) => other.barcode === product.barcode) === index)), []);
  const pair = products.filter((product) => selected.includes(product.barcode ?? ""));
  const observation = (product: DiscoveryProduct, nutrient: string) => (product.nutrition_observations ?? []).find((item) => item.nutrient_id === nutrient && item.value !== null);
  const selectedProduct = (product: DiscoveryProduct) => selected.includes(product.barcode ?? "");
  const add = (product: DiscoveryProduct) => { if (!product.barcode) return; if (selectedProduct(product)) return setMessage("That product is already selected."); if (selected.length === 2) return setMessage("Remove one selected product before adding another."); setProducts((current) => current.some((item) => item.barcode === product.barcode) ? current : [...current, product]); setSelected((current) => addSelection(current, product.barcode!)); setMessage(""); };
  const search = () => { if (query.trim().length < 2) return setMessage("Enter at least two characters."); setMessage("Searching the India-first catalogue…"); void api.searchProducts(query.trim()).then(({ results }) => { setMatches(results); setMessage(results.length ? "Choose a product to compare." : "No catalogue records found."); }).catch(() => setMessage("Product search is unavailable right now.")); };
  const format = (product: DiscoveryProduct, nutrient: string) => { const item = observation(product, nutrient); return item ? `${item.value} ${item.unit ?? ""} (${item.basis.replace("per_", "per ")})` : "Not supplied"; };
  const nutrients = pair.length === 2 ? Object.keys(labels).filter((nutrient) => observation(pair[0], nutrient) || observation(pair[1], nutrient)) : [];
  return <section className="collection-page"><span className="eyebrow">Compare products</span><h1>Compare catalogue records</h1><p>Use only same-basis, same-unit measurements for direct nutrition comparisons.</p><form className="compare-search" onSubmit={(event) => { event.preventDefault(); search(); }}><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by product, brand or ingredient" /><button>Search</button></form>{message && <p className="compare-search-message" role="status">{message}</p>}{matches.length > 0 && <div className="compare-matches">{matches.map((product) => <button type="button" key={product.barcode} disabled={selectedProduct(product)} onClick={() => add(product)}><ProductImage product={product} className="compare-product-image" /><span><b>{product.name}</b><small>{[product.brand, product.source_category].filter(Boolean).join(" · ")}</small></span><em>{selectedProduct(product) ? "Added" : "Add"}</em></button>)}</div>}{products.length === 0 && <div className="empty-state">Search for up to two products to start comparing.</div>}{products.length > 0 && <div className="compare-selected">{products.map((product) => <article key={product.barcode}><ProductImage product={product} className="compare-product-image" /><div><b>{product.name}</b><small>{[product.brand, product.source_category].filter(Boolean).join(" · ") || "Catalogue record"}</small></div><button type="button" onClick={() => selectedProduct(product) ? setSelected((current) => removeSelection(current, product.barcode ?? "")) : add(product)}>{selectedProduct(product) ? "Remove" : "Select"}</button></article>)}</div>}{pair.length === 2 && <div className="compare-table"><div><b>Field</b><b>{pair[0].name}</b><b>{pair[1].name}</b></div><ComparisonRow label="Barcode" left={pair[0].barcode ?? "Not supplied"} right={pair[1].barcode ?? "Not supplied"} /><ComparisonRow label="Data source" left={pair[0].source.title} right={pair[1].source.title} /><ComparisonRow label="Ingredients" left={pair[0].ingredients.length ? pair[0].ingredients.join(" · ") : "Not supplied"} right={pair[1].ingredients.length ? pair[1].ingredients.join(" · ") : "Not supplied"} /><ComparisonRow label="Allergens" left={pair[0].allergens?.length ? pair[0].allergens.join(", ") : "Not supplied"} right={pair[1].allergens?.length ? pair[1].allergens.join(", ") : "Not supplied"} />{nutrients.map((nutrient) => { const left = observation(pair[0], nutrient); const right = observation(pair[1], nutrient); return <ComparisonRow key={nutrient} label={labels[nutrient]} left={format(pair[0], nutrient)} right={format(pair[1], nutrient)} note={canCompareMeasurements(left, right) ? "Directly comparable" : left && right ? "Different basis or unit — do not compare directly" : "Incomplete data"} />; })}</div>}</section>;
}

const INSIGHTS: Insight[] = [
  { id: "ingredient-order", topic: "Labels", title: "Why ingredient order matters", summary: "For most packaged foods, ingredients are listed in descending order by weight or volume at the time of manufacture. Read the first few items first, then check the full list.", source: "https://fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf", sourceLabel: "FSSAI Labelling and Display Regulations", updated: "2026-12-04", image: "/assets/insights/ingredients.webp" },
  { id: "nutrition-basis", topic: "Labels", title: "Check the nutrition basis before comparing", summary: "A nutrition panel can be declared per 100 g, per 100 ml, per single-consumption pack, and may also show a serving. Compare like with like.", source: "https://fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf", sourceLabel: "FSSAI Labelling and Display Regulations", updated: "2026-12-04", image: "/assets/insights/nutrition-label.webp" },
  { id: "salt-context", topic: "Nutrition", title: "Salt is easy to miss in packaged foods", summary: "Processed foods and salty snacks can contribute substantial salt. Product comparisons are most useful when both labels use the same basis.", source: "https://www.who.int/news-room/fact-sheets/detail/sodium-reduction", sourceLabel: "WHO sodium reduction fact sheet", updated: "2026-05-11", image: "/assets/insights/salt.webp" },
  { id: "sugar-context", topic: "Nutrition", title: "Look at sugars in context", summary: "The label helps you compare products, but it is not a complete diet assessment. Consider serving size, frequency, and the rest of the diet.", source: "https://www.who.int/news-room/fact-sheets/detail/healthy-diet", sourceLabel: "WHO healthy diet fact sheet", updated: "2026-02-06", image: "/assets/insights/added-sugar.webp" },
  { id: "additive-reading", topic: "Ingredients", title: "Additive codes need context", summary: "An additive code on a label identifies a listed ingredient. It does not, by itself, establish that a product is safe or unsafe for an individual.", source: "https://fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf", sourceLabel: "FSSAI Labelling and Display Regulations", updated: "2026-12-04", image: "/assets/insights/additives.webp" },
  { id: "india-diet-guidance", topic: "Nutrition", title: "Use labels within an overall dietary pattern", summary: "A packaged-food label can help compare like-for-like options, but it cannot assess the overall quality of a person’s diet. India-specific dietary guidance emphasises varied foods and dietary patterns.", source: "https://www.nin.res.in/dietaryguidelines/pdfjs/locale/DGI07052024P.pdf", sourceLabel: "ICMR-NIN Dietary Guidelines for Indians 2024", updated: "2024-05-07", image: "/assets/insights/nutrition-label.webp" },
];
const dailyInsightIds = (day = new Date()) => {
  const dateKey = `${day.getFullYear()}-${day.getMonth() + 1}-${day.getDate()}`;
  let seed = Array.from(dateKey).reduce((total, character) => total * 31 + character.charCodeAt(0), 7);
  const pool = [...INSIGHTS];
  const ids: string[] = [];
  while (pool.length && ids.length < Math.min(4, INSIGHTS.length)) {
    seed = (seed * 1_103_515_245 + 12_345) >>> 0;
    ids.push(pool.splice(seed % pool.length, 1)[0].id);
  }
  return ids;
};
function InsightsPage() {
  const [topic, setTopic] = useState<"All" | Insight["topic"]>("All");
  const [bookmarks, setBookmarks] = useState<string[]>(() => { try { return JSON.parse(localStorage.getItem("parakh-insight-bookmarks") ?? "[]") as string[]; } catch { return []; } });
  const dailyIds = dailyInsightIds();
  const visible = INSIGHTS.filter((insight) => topic === "All" || insight.topic === topic).sort((first, second) => dailyIds.indexOf(first.id) - dailyIds.indexOf(second.id));
  const toggleBookmark = (id: string) => setBookmarks((current) => { const next = current.includes(id) ? current.filter((item) => item !== id) : [...current, id]; localStorage.setItem("parakh-insight-bookmarks", JSON.stringify(next)); return next; });
  return <section className="insights-page"><span className="eyebrow">Learn a little daily</span><h1>Food label insights</h1><p>Today&apos;s four picks change automatically each day. They are educational—not individual nutrition advice.</p><div className="daily-insight-note"><b>Today&apos;s picks</b><span>{new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })}</span></div><div className="insight-filter">{(["All", "Labels", "Nutrition", "Ingredients"] as const).map((item) => <button className={topic === item ? "active" : ""} key={item} onClick={() => setTopic(item)}>{item}</button>)}</div><div className="insights-grid">{visible.map((insight) => <article className={dailyIds.includes(insight.id) ? "daily-pick" : ""} key={insight.id}><img src={insight.image} alt="" /><div>{dailyIds.includes(insight.id) && <em>Today&apos;s pick</em>}<span>{insight.topic}</span><h2>{insight.title}</h2><p>{insight.summary}</p><small>Updated {new Date(insight.updated).toLocaleDateString()} · <a href={insight.source} target="_blank" rel="noreferrer">{insight.sourceLabel}</a></small><button onClick={() => toggleBookmark(insight.id)}>{bookmarks.includes(insight.id) ? "Bookmarked" : "Bookmark"}</button></div></article>)}</div></section>;
}
function EvidenceSources() { return <section className="insights-page evidence-sources"><h2>Sources and limits</h2><p>Regulations describe labelling obligations. Dietary recommendations and public-health guidance apply to populations, not individual products.</p>{EVIDENCE_SOURCES.map((source) => <article key={source.id}><b>{source.organization}</b><span>{source.kind.replace(/_/g, " ")} · {source.publicationOrVersionDate}</span><p>{source.title}{source.threshold ? `: ${source.threshold} ${source.unit}` : ""}. {source.context}</p><a href={source.url} target="_blank" rel="noreferrer">Original source</a></article>)}</section>; }
function Empty({ title, message }: { title: string; message: string }) { if (title === "Insights") return <><InsightsPage /><EvidenceSources /></>; return <section className="placeholder-page"><span className="eyebrow">Parakh workspace</span><h1>{title}</h1><p>{message}</p></section>; }
function App() { return <main className="app-shell"><aside className="sidebar"><NavLink className="brand" to="/"><img className="brand-logo" src="/assets/branding/parakh-logo.webp" alt="Parakh — Know Your Food" /></NavLink><nav>{nav.map((item) => <NavLink key={item.path} to={item.path} end={item.path === "/"}><Icon name={item.icon} /><span>{item.label}</span></NavLink>)}</nav><div className="sidebar-note"><img className="sidebar-leaf" src="/assets/branding/sidebar-leaf.webp" alt="" /><b>Evidence-led</b><p>label insights for packaged foods.</p></div></aside><section className="content">{useAuth().state.status === "loading" ? <div className="empty-state" role="status">Loading…</div> : <Routes><Route path="/" element={<Dashboard />} /><Route path="/scans" element={<ScansPage />} /><Route path="/account" element={<AccountPage />} /><Route path="/login" element={<AuthPage />} /><Route path="/register" element={<AuthPage initialMode="register" />} /><Route path="/scan" element={<ScanPage />} /><Route path="/reports/:reportId" element={<LabelReportPage />} /><Route path="/products/:barcode" element={<ProductPage />} /><Route path="/compare" element={<ComparePage />} /><Route path="/saved" element={<Collection kind="saved" />} /><Route path="/history" element={<Collection kind="history" />} /><Route path="/insights" element={<Empty title="Insights" message="Evidence content will appear here." />} /></Routes>}</section></main>; }
export default App;

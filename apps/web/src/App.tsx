import { useEffect, useRef, useState, type ReactNode } from "react";
import { NavLink, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { api, type DiscoveryProduct } from "./api/client";

type IconName = "home" | "scan" | "compare" | "saved" | "history" | "insights" | "search" | "bell" | "chevron" | "arrow" | "document";
const SAVED = "parakh-saved-products", HISTORY = "parakh-scan-history";
const nav = [{ icon: "home", label: "Home", path: "/" }, { icon: "scan", label: "Scan", path: "/scan" }, { icon: "compare", label: "Compare", path: "/compare" }, { icon: "saved", label: "Saved", path: "/saved" }, { icon: "history", label: "History", path: "/history" }, { icon: "insights", label: "Insights", path: "/insights" }] as { icon: IconName; label: string; path: string }[];
const getLocal = (key: string) => { try { return (JSON.parse(localStorage.getItem(key) ?? "[]") as DiscoveryProduct[]).map((product) => ({ ...product, ingredients: Array.isArray(product.ingredients) ? product.ingredients : [], nutrition: product.nutrition ?? null })); } catch { return []; } };
const saveLocal = (key: string, product: DiscoveryProduct) => localStorage.setItem(key, JSON.stringify([product, ...getLocal(key).filter((entry) => entry.barcode !== product.barcode)].slice(0, 30)));

function Icon({ name, size = 18 }: { name: IconName; size?: number }) { const paths: Record<IconName, ReactNode> = { home: <><path d="m3 10 9-7 9 7v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" /><path d="M9 21v-6h6v6" /></>, scan: <><path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3" /><path d="M7 12h10M8 9v6m3-6v6m3-6v6m3-6v6" /></>, compare: <><path d="M7 4v16M17 4v16M3 8h8M13 16h8" /><path d="m9 6 2 2-2 2m6 4-2 2 2 2" /></>, saved: <path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1Z" />, history: <><path d="M3 12a9 9 0 1 0 3-6.7" /><path d="M3 4v5h5M12 7v5l3 2" /></>, insights: <><path d="M9 18h6M10 22h4M8.3 15.2A7 7 0 1 1 16 15c-1.1.7-1.7 1.8-1.8 3H10c0-1.2-.6-2.3-1.7-2.8Z" /></>, search: <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 4 4" /></>, bell: <><path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 22h4" /></>, chevron: <path d="m9 18 6-6-6-6" />, arrow: <><path d="M5 12h14" /><path d="m13 6 6 6-6 6" /></>, document: <><path d="M6 3h8l4 4v14H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" /><path d="M14 3v5h5M8 13h8M8 17h5" /></> }; return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>; }

function Header() { const navigate = useNavigate(); const [query, setQuery] = useState(""); const [results, setResults] = useState<DiscoveryProduct[]>([]); const [message, setMessage] = useState(""); const search = () => { if (query.trim().length < 2) return setMessage("Enter at least two characters."); setMessage("Searching India catalogue…"); void api.searchProducts(query.trim()).then(({ results: found }) => { setResults(found); setMessage(found.length ? "" : "No Indian catalogue match. Try scanning the label."); }).catch(() => setMessage("Product search is unavailable right now.")); }; return <header className="topbar"><div className="search-wrap"><form className="search-box" onSubmit={(event) => { event.preventDefault(); search(); }}><Icon name="search" size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search products, brands or ingredients..." /><button className="search-submit">Search</button></form>{(message || results.length > 0) && <div className="search-results">{message && <p>{message}</p>}{results.map((item) => <button key={item.barcode} onClick={() => navigate(`/products/${item.barcode}`)}><span><b>{item.name}</b><small>{[item.brand, item.source_category].filter(Boolean).join(" · ")}</small></span><Icon name="arrow" size={15} /></button>)}{results.length > 0 && <small className="catalogue-note">India catalogue record · Not reviewed label facts.</small>}</div>}</div><div className="header-actions"><button className="icon-button" aria-label="Notifications"><Icon name="bell" /><i /></button><button className="profile"><span>N</span><Icon name="chevron" size={12} /></button></div></header>; }

function Dashboard() { const navigate = useNavigate(); const actions = [{ icon: "scan", title: "Barcode Scan", copy: "Scan any product label", path: "/scan" }, { icon: "compare", title: "Compare Products", copy: "See key differences", path: "/compare" }, { icon: "saved", title: "Saved Products", copy: "Your bookmarked items", path: "/saved" }, { icon: "history", title: "Scan History", copy: "Past scans and results", path: "/history" }] as { icon: IconName; title: string; copy: string; path: string }[]; const cards = [["Potato Chips", "potato-chips"], ["Instant Noodles", "instant-noodles"], ["Biscuits", "biscuits"], ["Breakfast Cereal", "breakfast-cereal"], ["Cola Drink", "cola-drink"]]; return <><Header /><section className="hero-panel"><img className="hero-photo" src="/assets/food/hero-banner.webp" alt="Packaged foods" /><div className="hero-copy"><span className="eyebrow">Know what&apos;s inside</span><h1>Know what&apos;s inside<br />your food</h1><p>Ingredients, nutrition, additives and evidence — all in one place.</p><button className="primary-button" onClick={() => navigate("/scan")}><Icon name="scan" /> Scan a Label <Icon name="arrow" /></button></div></section><section className="quick-actions">{actions.map((action) => <button key={action.path} onClick={() => navigate(action.path)}><span className="quick-icon"><Icon name={action.icon} /></span><span className="quick-copy"><b>{action.title}</b><small>{action.copy}</small></span><Icon name="chevron" /></button>)}</section><div className="section-title"><h2>Today’s Insight</h2><button onClick={() => navigate("/insights")}>See all <Icon name="arrow" size={13} /></button></div><article className="insight-card"><span className="insight-icon"><Icon name="document" /></span><div><span className="eyebrow">Ingredient focus</span><h3>Ultra-processed ingredients: what to know</h3><p>Many packaged foods use multiple additives, refined ingredients and processing steps. We explain what’s in the label, why it’s used and what the evidence says.</p></div><img className="insight-photo" src="/assets/insights/ingredients.webp" alt="Ingredient jar" /></article><div className="section-title"><h2>Recent Scans</h2><button onClick={() => navigate("/history")}>See all <Icon name="arrow" size={13} /></button></div><section className="scan-grid">{cards.map(([name, image]) => <button className="scan-card" key={name} onClick={() => navigate("/scan")}><div className="product-art"><img src={`/assets/food/${image}.webp`} alt={name} /></div><b>{name}</b><small>Scan to view details <Icon name="chevron" size={12} /></small></button>)}</section></>; }

type BarcodeCandidate = { rawValue: string };
type BarcodeDetectorConstructor = new (options?: { formats?: string[] }) => { detect(source: ImageBitmapSource): Promise<BarcodeCandidate[]> };

function ScanPage() {
  const navigate = useNavigate();
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const scanner = useRef<number | null>(null);
  const findingProduct = useRef(false);
  const [barcode, setBarcode] = useState("");
  const [preview, setPreview] = useState("");
  const [cameraActive, setCameraActive] = useState(false);
  const [message, setMessage] = useState("Use the camera, upload a barcode image, or enter a barcode manually.");
  const [nutrition, setNutrition] = useState<Record<string, { value: number; unit: string | null; raw: string; confidence: number }> | null>(null);
  const [ingredients, setIngredients] = useState<string[]>([]);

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
    setPreview(URL.createObjectURL(file));
    setNutrition(null);
    setIngredients([]);
    setMessage("Reading label candidates…");
    void Promise.all([api.extractNutrition(file), api.extractIngredients(file), detectImageBarcode(file)]).then(([nutritionResult, ingredientResult, detectedBarcode]) => {
      setNutrition(nutritionResult.nutrients);
      setIngredients(ingredientResult.tokens);
      if (detectedBarcode) setBarcode(detectedBarcode);
      setMessage(detectedBarcode ? "Barcode detected and OCR candidates extracted. Review the label, then find the product." : "OCR candidates extracted. Review them against the package before relying on them.");
    }).catch((error: Error) => setMessage(error.message));
  };

  return <section className="scan-page"><span className="eyebrow">Barcode & label scan</span><h1>Find a product from its pack</h1><p>India catalogue first, with nutrition and ingredient candidates shown for review from your uploaded label image.</p><div className="scan-layout"><div className="camera-panel"><video ref={video} autoPlay muted playsInline /><div className="scan-frame">{cameraActive ? "Hold barcode inside frame" : "Start camera to scan"}</div><button className="primary-button" onClick={() => void startCamera()}><Icon name="scan" /> {cameraActive ? "Restart camera" : "Start camera"}</button></div><div className="scan-options"><label className="upload-tile"><input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" onChange={(event) => { const file = event.target.files?.[0]; if (file) upload(file); }} />Upload nutrition or pack image</label>{preview && <img className="scan-preview" src={preview} alt="Selected product label" />}{nutrition && <div className="nutrition-candidates"><b>Extracted nutrition candidates — review against label</b>{Object.entries(nutrition).map(([key, value]) => <span key={key}>{key.replace(/_/g, " ")}: <strong>{value.value} {value.unit ?? ""}</strong></span>)}</div>}{ingredients.length > 0 && <div className="ingredient-candidates"><b>OCR ingredient text — unreviewed</b><textarea value={ingredients.join(", ")} onChange={(event) => setIngredients(event.target.value.split(",").map((item) => item.trim()).filter(Boolean))} /><small>Correct this text before using it as a label statement.</small></div>}<form className="barcode-form" onSubmit={(event) => { event.preventDefault(); lookup(); }}><label>Barcode number</label><div><input value={barcode} onChange={(event) => setBarcode(event.target.value)} inputMode="numeric" placeholder="e.g. 8901058017687" /><button>Find product</button></div></form><p className="scan-status">{message}</p></div></div></section>;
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
  return <article className="product-page"><span className="eyebrow">India catalogue</span><h1>{product.name}</h1><p className="product-subtitle">{[product.brand, product.source_category].filter(Boolean).join(" · ") || "Catalogue record"}</p><button className="save-product" onClick={() => saveLocal(SAVED, product)}>Save product</button><dl><div><dt>Barcode</dt><dd>{product.barcode}</dd></div><div><dt>Review status</dt><dd>Not evaluated</dd></div><div><dt>Source</dt><dd>Open Food Facts</dd></div><div><dt>Retrieved</dt><dd>{new Date(product.source.retrieved_at).toLocaleDateString()}</dd></div></dl>{product.nutrition && Object.keys(product.nutrition).length > 0 && <section className="catalogue-facts"><h2>Catalogue nutrition values</h2><p>Per 100 g where supplied by the catalogue. Review against the product pack.</p><div>{Object.entries(product.nutrition).map(([key, value]) => <span key={key}><small>{nutritionNames[key] ?? key}</small><b>{value} {nutritionUnit(key)}</b></span>)}</div></section>}{product.ingredients.length > 0 && <section className="catalogue-ingredients"><h2>Catalogue ingredient text</h2><p>{product.ingredients.join(" · ")}</p></section>}<p className="product-disclaimer">Catalogue discovery record only. Parakh has not reviewed it against the product label.</p></article>;
}

function Collection({ kind }: { kind: "saved" | "history" }) { const navigate = useNavigate(); const [products, setProducts] = useState<DiscoveryProduct[]>([]); useEffect(() => setProducts(getLocal(kind === "saved" ? SAVED : HISTORY)), [kind]); return <section className="collection-page"><span className="eyebrow">Your device</span><h1>{kind === "saved" ? "Saved products" : "Scan history"}</h1><p>Stored only in this browser.</p>{products.length ? <div className="collection-grid">{products.map((item) => <button key={item.barcode} onClick={() => navigate(`/products/${item.barcode}`)}><b>{item.name}</b><small>{[item.brand, item.source_category].filter(Boolean).join(" · ")}</small><Icon name="arrow" /></button>)}</div> : <div className="empty-state">No products here yet. Search or scan a barcode to begin.</div>}</section>; }
function ComparePage() {
  const [products, setProducts] = useState<DiscoveryProduct[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  useEffect(() => setProducts([...getLocal(HISTORY), ...getLocal(SAVED)].filter((item, i, all) => all.findIndex((x) => x.barcode === item.barcode) === i)), []);
  const pair = products.filter((item) => selected.includes(item.barcode ?? ""));
  const nutritionNames: Record<string, string> = { energyKcal100g: "Energy", energy_kcal_100g: "Energy", sugars100g: "Sugars", sugars_100g: "Sugars", salt100g: "Salt", salt_100g: "Salt", saturatedFat100g: "Saturated fat", saturated_fat_100g: "Saturated fat", fiber100g: "Fibre", fiber_100g: "Fibre", proteins100g: "Protein", proteins_100g: "Protein" };
  const nutritionKeys = pair.length === 2 ? Array.from(new Set([...Object.keys(pair[0].nutrition ?? {}), ...Object.keys(pair[1].nutrition ?? {})])) : [];
  const nutritionValue = (product: DiscoveryProduct, key: string) => { const value = product.nutrition?.[key]; return value === undefined ? "Not supplied" : `${value} ${key.toLowerCase().includes("energy") ? "kcal" : "g"}`; };
  return <section className="collection-page"><span className="eyebrow">Compare products</span><h1>Compare catalogue records</h1><p>Select up to two products. Fields are not label reviewed.</p>{products.length ? <>{products.map((item) => <label className="compare-choice" key={item.barcode}><input type="checkbox" checked={selected.includes(item.barcode ?? "")} onChange={() => setSelected((all) => all.includes(item.barcode ?? "") ? all.filter((x) => x !== item.barcode) : all.length < 2 ? [...all, item.barcode ?? ""] : all)} />{item.name}</label>)}{pair.length === 2 && <div className="compare-table"><div><b>Field</b><b>{pair[0].name}</b><b>{pair[1].name}</b></div><div><span>Brand</span><span>{pair[0].brand ?? "Not supplied"}</span><span>{pair[1].brand ?? "Not supplied"}</span></div><div><span>Category</span><span>{pair[0].source_category ?? "Not supplied"}</span><span>{pair[1].source_category ?? "Not supplied"}</span></div>{nutritionKeys.map((key) => <div key={key}><span>{nutritionNames[key] ?? key} <small>per 100 g</small></span><span>{nutritionValue(pair[0], key)}</span><span>{nutritionValue(pair[1], key)}</span></div>)}</div>}</> : <div className="empty-state">Scan or save two products to compare them here.</div>}</section>;
}
function Empty({ title, message }: { title: string; message: string }) { return <section className="placeholder-page"><span className="eyebrow">Parakh workspace</span><h1>{title}</h1><p>{message}</p></section>; }
function App() { return <main className="app-shell"><aside className="sidebar"><NavLink className="brand" to="/"><img className="brand-logo" src="/assets/branding/parakh-logo.webp" alt="Parakh — Know Your Food" /></NavLink><nav>{nav.map((item) => <NavLink key={item.path} to={item.path} end={item.path === "/"}><Icon name={item.icon} /><span>{item.label}</span></NavLink>)}</nav><div className="sidebar-note"><img className="sidebar-leaf" src="/assets/branding/sidebar-leaf.webp" alt="" /><b>Evidence-led</b><p>label insights for packaged foods.</p></div></aside><section className="content"><Routes><Route path="/" element={<Dashboard />} /><Route path="/scan" element={<ScanPage />} /><Route path="/products/:barcode" element={<ProductPage />} /><Route path="/compare" element={<ComparePage />} /><Route path="/saved" element={<Collection kind="saved" />} /><Route path="/history" element={<Collection kind="history" />} /><Route path="/insights" element={<Empty title="Insights" message="Evidence content will appear here." />} /></Routes></section></main>; }
export default App;

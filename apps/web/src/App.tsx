import { useEffect, useState } from "react";
import { NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api/client";

type Scan = { name: string; kind: string; tone: string; emoji: string };

const recentScans: Scan[] = [
  { name: "Potato chips", kind: "Ingredients · Nutrition · Additives", tone: "orange", emoji: "🥔" },
  { name: "Instant noodles", kind: "Ingredients · Nutrition · Additives", tone: "yellow", emoji: "🍜" },
  { name: "Biscuits", kind: "Ingredients · Nutrition · Additives", tone: "cream", emoji: "🍪" },
  { name: "Breakfast cereal", kind: "Ingredients · Nutrition · Additives", tone: "red", emoji: "🥣" },
  { name: "Cola drink", kind: "Ingredients · Nutrition · Additives", tone: "dark", emoji: "🥤" },
];

const navItems = [["⌂", "Home", "/"], ["⌁", "Scan", "/scan"], ["⇄", "Compare", "/compare"], ["♡", "Saved", "/saved"], ["◷", "History", "/history"], ["◌", "Insights", "/insights"]] as const;

function PagePlaceholder({ title }: { title: string }) {
  return <section className="placeholder-page"><span className="eyebrow">Parakh workspace</span><h1>{title}</h1><p>This area is ready for its scheduled roadmap feature. The dashboard shell and navigation are live today.</p></section>;
}

function SectionTitle({ title, action }: { title: string; action: string }) {
  return <div className="section-title"><h2>{title}</h2><button>{action} →</button></div>;
}

function Dashboard() {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [apiState, setApiState] = useState<"checking" | "connected" | "offline">("checking");
  useEffect(() => { void api.health().then(() => setApiState("connected")).catch(() => setApiState("offline")); }, []);
  return <>
    <header className="topbar">
      <label className="search-box"><span>⌕</span><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search products, brands or ingredients" /></label>
      <div className="header-actions"><span className={`connection ${apiState}`} title={`API ${apiState}`} /><button className="icon-button" aria-label="Notifications">♧<i /></button><button className="profile" aria-label="Open profile">N<span>⌄</span></button></div>
    </header>
    <section className="hero-panel">
      <div className="hero-copy"><span className="eyebrow">Food labels, made clearer</span><h1>Know what’s inside<br />your food</h1><p>Ingredients, nutrition, additives and evidence — all in one place.</p><button className="primary-button" onClick={() => navigate("/scan")}><span>⌗</span> Scan a label <b>→</b></button><div className="hero-trust"><span>✓ Keeps uncertainty visible</span><span>⌁ Sources stay linked</span></div></div>
      <div className="food-still-life" aria-label="Illustration of packaged foods"><div className="sun" /><div className="drink">●</div><div className="bowl"><span>🥗</span></div><div className="chips">◒ ◒ ◒</div><div className="cookies">● ● ●</div><div className="table" /></div>
    </section>
    <section className="quick-actions" aria-label="Quick actions">
      <button onClick={() => navigate("/scan")}><span>▥</span><b>Barcode scan</b><small>Scan any product</small></button>
      <button onClick={() => navigate("/compare")}><span>⚖</span><b>Compare products</b><small>See key differences</small></button>
      <button onClick={() => navigate("/saved")}><span>▱</span><b>Saved products</b><small>Your bookmarked items</small></button>
      <button onClick={() => navigate("/history")}><span>◷</span><b>Scan history</b><small>Past scans and results</small></button>
    </section>
    <section className="how-it-works" aria-labelledby="how-it-works-title"><div><span className="eyebrow">A clearer label, in three steps</span><h2 id="how-it-works-title">See the label. Understand the details.</h2><p>Parakh separates what the pack says from what was calculated and what still needs review.</p></div><ol><li><span>1</span><b>Scan or search</b><small>Find a product or capture its label.</small></li><li><span>2</span><b>Review what was found</b><small>See ingredients, nutrition and declared allergens.</small></li><li><span>3</span><b>Follow the evidence</b><small>Understand each result with its source and status.</small></li></ol></section>
    <SectionTitle title="Today’s insight" action="See all" />
    <article className="insight-card"><div className="document-mark">▧</div><div><h2>Ultra-processed ingredients: what to know</h2><p>Many packaged foods use multiple additives, refined ingredients and processing steps. Parakh shows what’s on the label, why it’s used and what the evidence says.</p></div><div className="jar" aria-hidden="true">●<span>●</span><span>●</span><span>●</span></div></article>
    <SectionTitle title="Recent scans" action="See all" />
    <section className="scan-grid">{recentScans.map((scan) => <button key={scan.name} className="scan-card" onClick={() => navigate("/history")}><div className={`product-picture ${scan.tone}`}>{scan.emoji}</div><b>{scan.name}</b><small>{scan.kind} <span>›</span></small></button>)}</section>
  </>;
}

export default function App() {
  return <main className="app-shell"><aside className="sidebar"><NavLink className="brand" to="/"><img className="brand-mark" src="/assets/parakh-plate-logo.webp" alt="Parakh plate logo" /><span><strong>PARAKH<span>•</span></strong><small>Know Your Food</small></span></NavLink><nav>{navItems.map(([icon, label, path]) => <NavLink key={path} to={path} end={path === "/"}><span>{icon}</span>{label}</NavLink>)}</nav><div className="sidebar-note"><div className="leaf">⌁</div><b>Evidence-led</b><p>label insights for packaged foods.</p></div></aside><section className="content"><Routes><Route path="/" element={<Dashboard />} /><Route path="/scan" element={<PagePlaceholder title="Scan a label" />} /><Route path="/compare" element={<PagePlaceholder title="Compare products" />} /><Route path="/saved" element={<PagePlaceholder title="Saved products" />} /><Route path="/history" element={<PagePlaceholder title="Scan history" />} /><Route path="/insights" element={<PagePlaceholder title="Insights" />} /></Routes></section></main>;
}

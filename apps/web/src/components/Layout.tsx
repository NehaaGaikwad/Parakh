import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api, type DiscoveryProduct } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Brand } from "./Brand";
import { usePointerTilt } from "../lib/motion";
import { CONTACT_EMAIL } from "../lib/contact";
import { Icon, type IconName } from "./Icon";
import { ProductImage } from "./ProductImage";

const NAV: { path: string; label: string; icon: IconName }[] = [
  { path: "/", label: "Home", icon: "home" },
  { path: "/products", label: "Explore", icon: "grid" },
  { path: "/scan", label: "Scan", icon: "scan" },
  { path: "/compare", label: "Compare", icon: "compare" },
  { path: "/saved", label: "Saved", icon: "bookmark" },
  { path: "/history", label: "History", icon: "history" },
  { path: "/insights", label: "Insights", icon: "bulb" },
];

function SearchBar() {
  const navigate = useNavigate();
  const location = useLocation();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [results, setResults] = useState<DiscoveryProduct[] | null>(null);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => { setOpen(false); }, [location]);
  useEffect(() => {
    const close = (event: MouseEvent) => { if (!box.current?.contains(event.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  useEffect(() => {
    const term = query.trim();
    if (term.length < 2) { setResults(null); return; }
    let active = true;
    const timer = window.setTimeout(() => {
      api.browseProducts({ q: term, sort: "relevance", pageSize: 6 }).then((found) => { if (active) setResults(found.results); }).catch(() => { if (active) setResults([]); });
    }, 220);
    return () => { active = false; window.clearTimeout(timer); };
  }, [query]);

  const submit = () => {
    const term = query.trim();
    if (term.length < 2) return;
    setOpen(false);
    navigate(/^\d{8,14}$/.test(term) ? `/products/${term}` : `/products?q=${encodeURIComponent(term)}`);
  };

  return (
    <div className="search" ref={box}>
      <form role="search" onSubmit={(event) => { event.preventDefault(); submit(); }}>
        <Icon name="search" />
        <input value={query} aria-label="Search products" placeholder="Search a product, brand or barcode" onFocus={() => setOpen(true)} onKeyDown={(event) => { if (event.key === "Escape") setOpen(false); }} onChange={(event) => { setQuery(event.target.value); setOpen(true); }} />
      </form>
      {open && results && (
        <div className="search-panel">
          {results.map((item) => (
            <Link key={item.barcode} to={`/products/${item.barcode}`} onClick={() => setQuery("")}>
              <ProductImage product={item} thumb className="search-thumb" />
              <span><b>{item.name}</b><small>{[item.brand, item.quantity].filter(Boolean).join(" · ")}</small></span>
            </Link>
          ))}
          {results.length === 0 && <p>Not in the India catalogue yet. Press Enter to search Open Food Facts.</p>}
          <button type="button" onClick={submit}>See all results for “{query.trim()}” <Icon name="arrow" size={15} /></button>
        </div>
      )}
    </div>
  );
}

function ProfileMenu() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  if (auth.state.status !== "signedIn") return <Link className="sign-in-link" to="/login">Sign in</Link>;
  const { user } = auth.state;
  const go = (path: string) => { setOpen(false); navigate(path); };
  return (
    <div className="profile-menu">
      <button type="button" className="avatar" aria-haspopup="menu" aria-expanded={open} aria-label={`Account menu for ${user.email}`} onClick={() => setOpen((value) => !value)}>{user.email.charAt(0).toUpperCase()}</button>
      {open && (
        <div className="profile-popover" role="menu">
          <b>{user.email}</b><small>{user.role === "user" ? "Signed in" : `Signed in · ${user.role}`}</small>
          <button type="button" role="menuitem" onClick={() => go("/scans")}>Your scans</button>
          <button type="button" role="menuitem" onClick={() => go("/account")}>Account &amp; privacy</button>
          <button type="button" role="menuitem" onClick={() => { setOpen(false); void auth.logout().finally(() => navigate("/")); }}>Sign out</button>
        </div>
      )}
    </div>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  usePointerTilt();
  return (
    <>
      <a className="skip-link" href="#content">Skip to content</a>
      <header className="site-header">
        <div className="wrap header-row">
          <Link className="brand" to="/" aria-label="Parakh — Know Your Food, home"><Brand /></Link>
          <SearchBar />
          <ProfileMenu />
        </div>
        <nav className="wrap main-nav" aria-label="Main">
          {NAV.map((item) => <NavLink key={item.path} to={item.path} end={item.path === "/"}><Icon name={item.icon} size={17} /><span>{item.label}</span></NavLink>)}
        </nav>
      </header>
      <main className="wrap page" id="content" tabIndex={-1}><div className="page-enter" key={pathname}>{children}</div></main>
      <footer className="site-footer">
        <div className="wrap footer-grid">
          <div><Link className="brand footer-brand" to="/"><Brand /></Link><p>Evidence-led label information for packaged food in India.</p></div>
          <div><b>Explore</b><Link to="/products">All products</Link><Link to="/compare">Compare</Link><Link to="/insights">Label insights</Link></div>
          <div><b>Parakh</b><Link to="/about">About Parakh</Link><Link to="/methodology">Data sources &amp; methodology</Link>{CONTACT_EMAIL && <a href={`mailto:${CONTACT_EMAIL}`}>Contact &amp; feedback</a>}</div>
          <div><b>Your data</b><Link to="/privacy">Privacy policy</Link><Link to="/terms">Terms of use</Link><Link to="/account-deletion">Account deletion</Link></div>
          <div><b>Good to know</b><p>Catalogue records are community data and have not been checked against the pack. Always read the label; this is not medical advice.</p></div>
        </div>
        <p className="wrap attribution"><Link to="/methodology">Sources and photo credits</Link> · Product data © <a href="https://world.openfoodfacts.org" target="_blank" rel="noreferrer">Open Food Facts</a> contributors (<a href="https://opendatacommons.org/licenses/odbl/1-0/" target="_blank" rel="noreferrer">ODbL</a>). Product photos <a href="https://creativecommons.org/licenses/by-sa/3.0/" target="_blank" rel="noreferrer">CC BY-SA 3.0</a>.</p>
      </footer>
    </>
  );
}

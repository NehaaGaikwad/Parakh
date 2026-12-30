import { api, type DiscoveryProduct } from "../api/client.ts";

export type MarkKind = "saved" | "history";
const KINDS: Record<MarkKind, string> = { saved: "parakh-saved-products", history: "parakh-scan-history" };

// The server is the record for saved products and history. localStorage is only a per-user cache so other
// screens render instantly; it is keyed by user id so a shared browser never shows one person's history to another.
let scope: string | null = null;
export const setMarksScope = (userId: string | null): void => { scope = userId; };
export const scopedKey = (base: string): string => (scope ? `${base}:${scope}` : base);
export const kindForKey = (base: string): MarkKind | null => (base === KINDS.saved ? "saved" : base === KINDS.history ? "history" : null);

/** Best-effort write-through. A failure never blocks the UI; the next successful sync converges. */
export function recordMark(base: string, product: DiscoveryProduct): void {
  const kind = kindForKey(base);
  if (!scope || !kind || !product.barcode) return;
  void api.putProduct(kind, product.barcode, product).catch(() => undefined);
}

const isProduct = (value: unknown): value is DiscoveryProduct => typeof value === "object" && value !== null && typeof (value as { barcode?: unknown }).barcode === "string";

/** One-time claim of this browser's pre-account list. It is removed only after the server accepted it. */
async function importLegacy(kind: MarkKind): Promise<void> {
  const legacy = localStorage.getItem(KINDS[kind]);
  if (!legacy) return;
  let items: unknown[] = [];
  try { const parsed = JSON.parse(legacy) as unknown; items = Array.isArray(parsed) ? parsed.filter(isProduct).slice(0, 200) : []; } catch { items = []; }
  if (items.length) await api.importProducts(kind, items);
  localStorage.removeItem(KINDS[kind]);
}

/** Load the server list and refresh the per-user cache. Null means "could not load; use the cache". */
export async function loadMarks(kind: MarkKind): Promise<DiscoveryProduct[] | null> {
  if (!scope) return null;
  try {
    await importLegacy(kind);
    const products = (await api.listProducts(kind)).map((mark) => mark.snapshot).filter(isProduct);
    localStorage.setItem(scopedKey(KINDS[kind]), JSON.stringify(products.slice(0, 30)));
    return products;
  } catch { return null; }
}

export function clearMarksCache(): void { Object.values(KINDS).forEach((base) => localStorage.removeItem(scopedKey(base))); }

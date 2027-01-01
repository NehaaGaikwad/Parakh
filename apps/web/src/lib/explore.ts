import type { DiscoveryProduct, SortKey } from "../api/client";

export const PAGE_SIZE = 24;

export const SORT_GROUPS: { label: string; options: [SortKey, string][] }[] = [
  { label: "General", options: [["popular", "Most popular"], ["name", "Name A–Z"], ["name_desc", "Name Z–A"]] },
  { label: "Energy", options: [["energy_desc", "Highest energy"], ["energy_asc", "Lowest energy"]] },
  { label: "Protein", options: [["protein_desc", "Highest protein"], ["protein_asc", "Lowest protein"]] },
  { label: "Total sugars", options: [["sugars_desc", "Highest total sugars"], ["sugars_asc", "Lowest total sugars"]] },
  { label: "Sodium", options: [["sodium_desc", "Highest sodium"], ["sodium_asc", "Lowest sodium"]] },
];

const KNOWN = new Set<string>(["relevance", ...SORT_GROUPS.flatMap((group) => group.options.map(([key]) => key))]);

/** A sort typed into the address bar that we do not offer falls back to the default. */
export const readSort = (value: string | null, query: string): SortKey => {
  const sort = value && KNOWN.has(value) && (value !== "relevance" || query) ? value : query ? "relevance" : "popular";
  return sort as SortKey;
};

export const isNutrientSort = (sort: SortKey) => /_(asc|desc)$/.test(sort) && sort !== "name_desc";

export const readPage = (value: string | null) => {
  const page = Number(value);
  return Number.isInteger(page) && page > 0 ? Math.min(page, 1000) : 1;
};

export const pageCount = (total: number, size = PAGE_SIZE) => Math.max(1, Math.ceil(total / size));

export const resultRange = (total: number, page: number, size = PAGE_SIZE) => {
  if (!total) return "No products";
  const count = (value: number) => value.toLocaleString("en-IN");
  return `Showing ${count((page - 1) * size + 1)}–${count(Math.min(page * size, total))} of ${count(total)} ${total === 1 ? "product" : "products"}`;
};

const identity = (product: DiscoveryProduct) => [product.brand, product.name, product.quantity].map((part) => (part ?? "").toLowerCase().replace(/\s+/g, "")).join("|");

/** Barcodes of listed products that look identical to another, so each card can be told apart. */
export const lookAlikes = (products: DiscoveryProduct[]) => {
  const seen = new Map<string, number>();
  for (const product of products) seen.set(identity(product), (seen.get(identity(product)) ?? 0) + 1);
  return new Set(products.filter((product) => (seen.get(identity(product)) ?? 0) > 1).map((product) => product.barcode));
};

/** "100 g", "100 ml", or "100 g or ml" when the record does not say which. */
export const per100 = (product: DiscoveryProduct) => (product.basis_confirmed === false ? "100 g or ml" : `100 ${product.nutrition_unit ?? "g"}`);

import assert from "node:assert/strict";
import test from "node:test";
import { persistedProduct } from "../src/lib/productPersistence.ts";

test("temporary browser image URLs are never retained in saved products", () => {
  const product = persistedProduct({ name: "Tea", barcode: "8901", brand: null, source_category: null, catalogue_tier: "live_fallback", ingredients: [], nutrition: null, image_url: "blob:temporary", source: { kind: "catalogue_provider", provider: "open_food_facts", provider_product_id: "8901", locator: "https://example.test", title: "source", retrieved_at: "2026-01-01T00:00:00Z" } });
  assert.equal(product.image_url, null);
});

test("remote image URLs survive persistence normalization", () => {
  const product = persistedProduct({ name: "Tea", barcode: "8901", brand: null, source_category: null, catalogue_tier: "live_fallback", ingredients: [], nutrition: null, image_url: "https://images.example/tea.jpg", source: { kind: "catalogue_provider", provider: "open_food_facts", provider_product_id: "8901", locator: "https://example.test", title: "source", retrieved_at: "2026-01-01T00:00:00Z" } });
  assert.equal(product.image_url, "https://images.example/tea.jpg");
});

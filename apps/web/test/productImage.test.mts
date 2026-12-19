import assert from "node:assert/strict";
import test from "node:test";
import { productImageUrl } from "../src/lib/productImage.ts";

const base = { name: "Product", barcode: "8901052005062", brand: null, source_category: null, catalogue_tier: "live_fallback" as const, ingredients: [], nutrition: null, source: { kind: "catalogue_provider" as const, provider: "open_food_facts", provider_product_id: "x", locator: "https://example.test/x", title: "source", retrieved_at: "2026-01-01T00:00:00Z" } };
test("uses only provider-declared safe HTTP image URLs", () => {
  assert.equal(productImageUrl({ ...base, image_url: "https://images.example/product.jpg" }), "https://images.example/product.jpg");
  assert.equal(productImageUrl({ ...base, image_url: "javascript:alert(1)" }), null);
  assert.equal(productImageUrl({ ...base, image_url: null }), null);
});

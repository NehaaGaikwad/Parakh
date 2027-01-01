import assert from "node:assert/strict";
import test from "node:test";
import { isNutrientSort, lookAlikes, pageCount, per100, readPage, readSort, resultRange } from "../src/lib/explore.ts";

test("page numbers and ranges come from the filtered total", () => {
  assert.equal(pageCount(5458), 228);
  assert.equal(pageCount(0), 1);
  assert.equal(resultRange(5458, 1), "Showing 1–24 of 5,458 products");
  assert.equal(resultRange(50, 3), "Showing 49–50 of 50 products");
  assert.equal(resultRange(0, 1), "No products");
  assert.equal(readPage("-2"), 1);
  assert.equal(readPage("2.5"), 1);
  assert.equal(readPage("999999"), 1000);
});

test("unknown sorts fall back, and name sorting is not a nutrient sort", () => {
  assert.equal(readSort("healthiest", ""), "popular");
  assert.equal(readSort("relevance", ""), "popular");
  assert.equal(readSort(null, "cola"), "relevance");
  assert.equal(isNutrientSort("name_desc"), false);
  assert.equal(isNutrientSort("sodium_asc"), true);
});

test("only identical looking records are marked, and pack size keeps variants apart", () => {
  const item = (barcode: string, quantity: string | null) => ({ barcode, brand: "B", name: "Bourbon", quantity }) as never;
  assert.deepEqual([...lookAlikes([item("1", "50g"), item("2", "50 g"), item("3", "60g")])], ["1", "2"]);
});

test("an unknown basis is not labelled as grams", () => {
  assert.equal(per100({ nutrition_unit: "g", basis_confirmed: false } as never), "100 g or ml");
  assert.equal(per100({ nutrition_unit: "ml" } as never), "100 ml");
});

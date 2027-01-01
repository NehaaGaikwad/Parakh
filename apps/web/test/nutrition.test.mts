import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import type { DiscoveryProduct } from "../src/api/client.ts";
import { amountIn, basisQuantity, formatNumber, formatPercent, formatValue, nutritionRows, servingsPerPack } from "../src/lib/nutrition.ts";

type Observation = NonNullable<DiscoveryProduct["nutrition_observations"]>[number];
const seen = (nutrient_id: string, value: string, unit: string, extra: Partial<Observation> = {}): Observation =>
  ({ nutrient_id, value, unit, basis: "per_100g", original_field: `${nutrient_id}_100g`, derivation: null, issues: [], ...extra });

const reference = { values: { energy: { amount: 2000, unit: "kcal" }, fat: { amount: 67, unit: "g" }, saturated_fat: { amount: 22, unit: "g" }, added_sugars: { amount: 50, unit: "g" }, sodium: { amount: 2000, unit: "mg" }, salt: { amount: 5, unit: "g" } } };

const product = (observations: Observation[], extra: Record<string, unknown> = {}) =>
  ({ nutrition_observations: observations, serving_amount: { value: 20, unit: "g" }, pack_amount: { value: 78, unit: "g" }, health: { reference }, ...extra }) as unknown as DiscoveryProduct;

const kurkure = product([
  seen("energy", "557", "kcal"), seen("fat", "33.7", "g"), seen("saturated_fat", "7.7", "g"),
  seen("sugars", "2.2", "g"), seen("salt", "1.99", "g"), seen("sodium", "796", "mg"),
]);
const row = (target: DiscoveryProduct, quantity: number, id: string) => nutritionRows(target, quantity).find((item) => item.id === id)!;
const close = (actual: number | null, expected: number) => assert.ok(actual !== null && Math.abs(actual - expected) < 1e-9, `${actual} is not ${expected}`);

test("Kurkure: one 20 g serving", () => {
  const expected: Record<string, number> = { energy: 111.4, fat: 6.74, saturated_fat: 1.54, sugars: 0.44, sodium: 159.2 };
  for (const [id, value] of Object.entries(expected)) close(row(kurkure, 20, id).amount, value);
  close(row(kurkure, 20, "sodium").percent, 7.96);
  assert.equal(row(kurkure, 20, "salt"), undefined, "salt is not counted a second time");
  assert.match(row(kurkure, 20, "sodium").equivalent!, /0\.4 g salt/);
});

test("Kurkure: the whole 78 g pack", () => {
  const expected: Record<string, number> = { energy: 434.46, fat: 26.286, saturated_fat: 6.006, sugars: 1.716, sodium: 620.88 };
  for (const [id, value] of Object.entries(expected)) close(row(kurkure, 78, id).amount, value);
  close(row(kurkure, 78, "sodium").percent, 31.044);
  assert.match(row(kurkure, 78, "sodium").equivalent!, /1\.55 g salt/);
});

test("servings per pack and selectable quantities", () => {
  close(servingsPerPack(kurkure), 3.9);
  assert.equal(basisQuantity(kurkure, "per100", ""), 100);
  assert.equal(basisQuantity(kurkure, "serving", ""), 20);
  assert.equal(basisQuantity(kurkure, "pack", ""), 78);
  assert.equal(basisQuantity(kurkure, "custom", "35"), 35);
  for (const bad of ["", "0", "-5", "abc", "60000"]) assert.equal(basisQuantity(kurkure, "custom", bad), null);
  const unknown = product([], { serving_amount: null });
  assert.equal(basisQuantity(unknown, "serving", ""), null);
  assert.equal(servingsPerPack(unknown), null);
  assert.equal(servingsPerPack(product([], { pack_amount: { value: 10, unit: "g" } })), null);
});

test("total sugars get no share of a day and missing added sugars stay missing", () => {
  assert.equal(row(kurkure, 100, "sugars").percent, null);
  const added = row(kurkure, 100, "added_sugars");
  assert.equal(added.amount, null);
  assert.equal(added.origin, "missing");
  close(row(product([seen("added_sugars", "10", "g")]), 100, "added_sugars").percent, 20);
});

test("calculated, disputed and zero values", () => {
  const derived = product([seen("salt", "1.99", "g", { derivation: "salt (g) = sodium (mg) x 2.5 / 1000" })]);
  assert.equal(row(derived, 100, "salt").origin, "calculated");
  const disputed = product([seen("salt", "2.39", "g", { issues: ["salt_sodium_conflict"] })]);
  assert.equal(row(disputed, 100, "salt").percent, null);
  assert.match(formatValue(disputed, "salt")!, /needs checking/);
  const zero = product([seen("sodium", "0", "mg")]);
  assert.equal(row(zero, 100, "sodium").amount, 0);
  assert.equal(row(zero, 100, "sodium").percent, 0);
  assert.equal(row(zero, 100, "sodium").equivalent, null);
  const conflict = product([seen("sodium", "836", "mg", { issues: ["salt_sodium_conflict"] }), seen("salt", "2.39", "g", { issues: ["salt_sodium_conflict"] })]);
  assert.equal(row(conflict, 100, "sodium").amount, 836);
  assert.equal(row(conflict, 100, "salt").amount, 2.39);
});

test("no reference means no percentage, and rounding happens only for display", () => {
  assert.equal(row(product([seen("sodium", "500", "mg")], { health: undefined }), 100, "sodium").percent, null);
  assert.equal(formatNumber(amountIn(0.5, 1)), "<0.01");
  assert.equal(formatPercent(0.4), "<1%");
  close(amountIn(1.99, 100), 1.99);
});

test("KitKat: one serving matches the pack and the whole pack is that serving", () => {
  const kitkat = product([seen("energy", "438", "kcal"), seen("sugars", "35.1", "g"), seen("added_sugars", "28.9", "g"), seen("saturated_fat", "24.5", "g"), seen("sodium", "97.4", "mg"), seen("salt", "0.2435", "g")],
    { serving_amount: { value: 11.9, unit: "g" }, pack_amount: { value: 11.9, unit: "g" } });
  assert.equal(servingsPerPack(kitkat), 1);
  for (const quantity of [basisQuantity(kitkat, "serving", ""), basisQuantity(kitkat, "pack", ""), basisQuantity(kitkat, "custom", "11.9")]) {
    assert.equal(formatNumber(row(kitkat, quantity!, "sugars").amount!), "4.18");
    assert.equal(Math.round(row(kitkat, quantity!, "energy").percent!), 3);
    assert.equal(Math.round(row(kitkat, quantity!, "added_sugars").percent!), 7);
    assert.equal(Math.round(row(kitkat, quantity!, "saturated_fat").percent!), 13);
    assert.equal(Math.round(row(kitkat, quantity!, "sodium").percent!), 1);
  }
});

test("the ingredient list and nutrition table cannot force sideways scrolling", () => {
  const css = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
  assert.match(css, /\.panels\.single \{ grid-template-columns: minmax\(0, 1fr\); \}/);
  assert.match(css, /\.ingredient-text \{[^}]*overflow-wrap/);
  assert.match(css, /@media \(max-width: 680px\) \{\s*\.nutrition-table table/);
});

import assert from "node:assert/strict";
import test from "node:test";

import { addSelection, canCompareMeasurements, removeSelection } from "../src/lib/comparison.ts";

test("comparison selection is unique, bounded to two products, and replaceable", () => {
  const first = addSelection([], "first");
  assert.deepEqual(addSelection(first, "first"), ["first"]);
  const pair = addSelection(first, "second");
  assert.deepEqual(addSelection(pair, "third"), ["first", "second"]);
  assert.deepEqual(removeSelection(pair, "first"), ["second"]);
  assert.deepEqual(addSelection(removeSelection(pair, "first"), "third"), ["second", "third"]);
});

test("measurements with different bases are never directly comparable", () => {
  assert.equal(canCompareMeasurements({ nutrient_id: "salt", value: "1", unit: "g", basis: "per_100g" }, { nutrient_id: "salt", value: "1", unit: "g", basis: "per_serving" }), false);
  assert.equal(canCompareMeasurements({ nutrient_id: "salt", value: "1", unit: "g", basis: "per_100g" }, { nutrient_id: "salt", value: "2", unit: "g", basis: "per_100g" }), true);
  assert.equal(canCompareMeasurements(undefined, { nutrient_id: "salt", value: "2", unit: "g", basis: "per_100g" }), false);
  assert.equal(canCompareMeasurements({ nutrient_id: "salt", value: "1", unit: "g", basis: "per_100g" }, { nutrient_id: "salt", value: null, unit: "g", basis: "per_100g" }), false);
  assert.equal(canCompareMeasurements({ nutrient_id: "salt", value: "1", unit: "g", basis: "unknown" }, { nutrient_id: "salt", value: "2", unit: "g", basis: "unknown" }), false);
});

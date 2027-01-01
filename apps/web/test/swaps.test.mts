import assert from "node:assert/strict";
import test from "node:test";
import { BADGE_TEXT, rowText } from "../src/lib/swaps.ts";

test("missing values are stated, never shown as zero", () => {
  assert.deepEqual(rowText({ nutrient: "sodium", label: "sodium", unit: "mg", selected: 796, alternative: null, verdict: "unknown" }), { label: "Sodium", theirs: "not listed", yours: "796 mg" });
});

test("no badge promises health or mentions price", () => {
  for (const text of Object.values(BADGE_TEXT)) assert.doesNotMatch(text, /healthy|safe|cheap|price/i);
});

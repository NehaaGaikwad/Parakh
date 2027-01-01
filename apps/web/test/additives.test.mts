import assert from "node:assert/strict";
import test from "node:test";
import { describeAdditive } from "../src/lib/additives.ts";

test("codes outside the short list are named from the register", () => {
  assert.equal(describeAdditive("E127").name, "Erythrosine");
  assert.equal(describeAdditive("INS 1520").name, "Propylene glycol");
  assert.equal(describeAdditive("E1100").name, "Alpha-Amylase");
});

test("sub-types and group codes are shown readably, and nothing is left without a name", () => {
  assert.deepEqual(describeAdditive("E500II"), { code: "E500(ii)", name: "Sodium bicarbonate", role: "Raising agent" });
  assert.equal(describeAdditive("E14XX").code, "E14XX");
  assert.equal(describeAdditive("E14XX").name, "Modified starch");
  assert.equal(describeAdditive("E9999").name, "Food additive");
});

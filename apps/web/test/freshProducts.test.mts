import assert from "node:assert/strict";
import test from "node:test";
import { refreshProducts } from "../src/lib/freshProducts.ts";

const stored = (barcode: string) => ({ barcode, name: `Stored ${barcode}`, health: { concerns: [{ level: "high" }] } }) as never;

test("badges from a stored copy are dropped when the product cannot be re-read", async () => {
  const [product] = await refreshProducts([stored("1")], () => Promise.reject(new Error("offline")));
  assert.equal(product.name, "Stored 1");
  assert.equal(product.health, undefined);
});

test("a re-read product replaces the stored copy, and entries past the limit show no badges", async () => {
  const [first, second] = await refreshProducts([stored("1"), stored("2")], async (barcode) => ({ barcode, name: "Fresh" }) as never, 1);
  assert.equal(first.name, "Fresh");
  assert.equal(second.health, undefined);
});

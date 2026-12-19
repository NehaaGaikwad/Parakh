import assert from "node:assert/strict";
import test from "node:test";

import { LocalLabelReportRepository } from "../src/lib/labelReports.ts";

class MemoryStorage {
  private readonly values = new Map<string, string>();

  getItem(key: string): string | null { return this.values.get(key) ?? null; }
  setItem(key: string, value: string): void { this.values.set(key, value); }
}

test("confirmation retains the original OCR candidate and writes a corrected review", () => {
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: new MemoryStorage() });
  const repository = new LocalLabelReportRepository();
  const originalNutrition = { sugars_g: { value: 12, unit: "g", raw: "12 g", confidence: 0.8 } };
  const report = repository.saveExtraction({ barcode: "8901234567890", originalNutrition, originalIngredients: ["sugar", "salt"] });

  const reviewed = repository.confirm(report.id, originalNutrition, ["sugar", "iodised salt"], "reviewer-1");
  const stored = repository.list()[0];

  assert.equal(reviewed.state, "corrected");
  assert.deepEqual(stored.originalIngredients, ["sugar", "salt"]);
  assert.deepEqual(stored.reviewedIngredients, ["sugar", "iodised salt"]);
  assert.equal(stored.reviewerId, "reviewer-1");
  assert.ok(stored.reviewedAt);
});

test("review request keys persist so a failed batch can be retried idempotently", () => {
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: new MemoryStorage() });
  const repository = new LocalLabelReportRepository();
  const report = repository.saveExtraction({ barcode: null, originalNutrition: {}, originalIngredients: ["salt"] });
  const first = repository.prepareReviewKeys(report.id, ["ingredients"]);
  const retry = repository.prepareReviewKeys(report.id, ["ingredients"]);
  assert.equal(first.reviewRequestKeys.ingredients, retry.reviewRequestKeys.ingredients);
});

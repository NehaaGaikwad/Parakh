import assert from "node:assert/strict";
import test from "node:test";
import { canApplyUploadResult, canStartAnalysis } from "../src/lib/uploadState.ts";

test("upload state prevents duplicate analysis and ignores stale responses", () => {
  assert.equal(canStartAnalysis("selected", true), true);
  assert.equal(canStartAnalysis("analysing", true), false);
  assert.equal(canStartAnalysis("idle", false), false);
  assert.equal(canApplyUploadResult(3, 2), false);
  assert.equal(canApplyUploadResult(3, 3), true);
});

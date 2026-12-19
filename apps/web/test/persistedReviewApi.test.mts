import assert from "node:assert/strict";
import test from "node:test";

import { ApiClient } from "../src/api/client.ts";

test("persisted extraction retrieval and review submission use the API resource", async () => {
  const requests: { url: string; method: string }[] = [];
  globalThis.fetch = async (input, init) => {
    requests.push({ url: String(input), method: init?.method ?? "GET" });
    return new Response(JSON.stringify(init?.method === "POST" ? { id: "run-1", status: "succeeded", candidates: [] } : { id: "run-1", status: "succeeded", candidates: [], result: {} }), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  const api = new ApiClient("https://api.example.test");
  await api.createExtraction({ source: { kind: "label_image", locator: "browser-upload://draft" }, engine: "rapidocr", mode: "label", status: "succeeded", result: {}, candidates: [] });
  await api.getExtraction("run-1");
  await api.submitReviewBatch("run-1", [{ original_field_id: "field-1", value: 12, idempotency_key: "11111111-1111-1111-1111-111111111111" }]);
  assert.deepEqual(requests.map((request) => [request.method, request.url]), [["POST", "https://api.example.test/extraction-runs"], ["GET", "https://api.example.test/extraction-runs/run-1"], ["POST", "https://api.example.test/extraction-runs/run-1/reviews/batch"]]);
});

test("persisted API failure is surfaced rather than reported as a saved review", async () => {
  globalThis.fetch = async () => new Response(JSON.stringify({ error: { message: "Review service unavailable" } }), { status: 503, headers: { "Content-Type": "application/json" } });
  const api = new ApiClient("https://api.example.test");
  await assert.rejects(api.submitReviewBatch("run-1", [{ original_field_id: "field-1", value: 12, idempotency_key: "11111111-1111-1111-1111-111111111111" }]), /Review service unavailable/);
});

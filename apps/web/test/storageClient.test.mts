import assert from "node:assert/strict";
import test, { beforeEach } from "node:test";

import { ApiClient } from "../src/api/client.ts";
import { clearMarksCache, loadMarks, recordMark, scopedKey, setMarksScope } from "../src/lib/productMarks.ts";
import { persistExtraction } from "../src/lib/scanPersistence.ts";

type Recorded = { url: string; method: string; headers: Record<string, string>; credentials?: RequestCredentials; body?: unknown };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const session = { user: { id: "u1", email: "a@example.test", role: "user" }, csrf_token: "csrf-token-1" };
const product = { name: "Biscuit", barcode: "8901", brand: null };

function mockFetch(respond: (request: Recorded) => Response) {
  const requests: Recorded[] = [];
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const recorded: Recorded = { url: String(input), method: init?.method ?? "GET", headers: { ...((init?.headers as Record<string, string>) ?? {}) }, credentials: init?.credentials, body: init?.body };
    requests.push(recorded);
    return respond(recorded);
  }) as typeof fetch;
  return requests;
}

const memory = new Map<string, string>();
beforeEach(() => {
  memory.clear();
  (globalThis as { localStorage?: Storage }).localStorage = { getItem: (k: string) => memory.get(k) ?? null, setItem: (k: string, v: string) => void memory.set(k, v), removeItem: (k: string) => void memory.delete(k), clear: () => memory.clear(), key: () => null, length: 0 } as Storage;
  setMarksScope(null);
});

const signedIn = async (api: ApiClient) => { mockFetch(() => json(session)); await api.login("a@example.test", "correct horse battery"); };

test("scan and image requests are credentialed and carry the CSRF token only when they change state", async () => {
  const api = new ApiClient("https://api.example.test");
  await signedIn(api);
  const requests = mockFetch((request) => request.method === "DELETE" ? new Response(null, { status: 204 }) : json({ id: "scan-1", total: 0, scans: [], images: [], extraction_runs: [], image_count: 0 }));
  await api.createScan("8901");
  await api.listScans();
  await api.getScan("scan-1");
  await api.deleteScan("scan-1");
  await api.deleteScanImage("scan-1", "img-1");
  const [create, list, get, delScan, delImage] = requests;
  for (const request of requests) assert.equal(request.credentials, "include");
  assert.equal(create.headers["X-CSRF-Token"], "csrf-token-1");
  assert.equal(delScan.headers["X-CSRF-Token"], "csrf-token-1");
  assert.equal(delImage.headers["X-CSRF-Token"], "csrf-token-1");
  assert.equal(list.headers["X-CSRF-Token"], undefined);
  assert.equal(get.headers["X-CSRF-Token"], undefined);
  assert.equal(delImage.method, "DELETE");
  assert.ok(delImage.url.endsWith("/scans/scan-1/images/img-1"));
});

test("image upload is multipart (no forced JSON content type), credentialed and protected", async () => {
  const api = new ApiClient("https://api.example.test");
  await signedIn(api);
  const requests = mockFetch(() => json({ id: "img-1", status: "active" }, 201));
  await api.uploadScanImage("scan-1", new File([new Uint8Array([1, 2, 3])], "label.png", { type: "image/png" }), "nutrition");
  const [upload] = requests;
  assert.equal(upload.credentials, "include");
  assert.equal(upload.headers["X-CSRF-Token"], "csrf-token-1");
  assert.notEqual(upload.headers["Content-Type"], "application/json", "the browser must set the multipart boundary");
  assert.ok(upload.body instanceof FormData);
  assert.equal((upload.body as FormData).get("panel"), "nutrition");
});

test("account deletion sends the password in the body only, then forgets the CSRF token", async () => {
  const api = new ApiClient("https://api.example.test");
  await signedIn(api);
  const requests = mockFetch(() => json({ id: "d1", status: "completed", requested_at: "2026-01-01T00:00:00Z", completed_at: null, backup_purge_due_at: null, note: "" }, 202));
  const status = await api.deleteAccount("my passphrase here");
  assert.equal(status.status, "completed");
  assert.equal(requests[0].method, "DELETE");
  assert.ok(!requests[0].url.includes("passphrase"));
  assert.deepEqual(JSON.parse(String(requests[0].body)), { password: "my passphrase here" });
  const after = mockFetch(() => json({ id: "x" }));
  await api.getScan("s").catch(() => undefined);
  await api.createScan(null).catch(() => undefined);
  assert.equal(after[1].headers["X-CSRF-Token"], undefined, "a deleted account's token must not be reused");
});

test("local product caches are scoped per user and recordMark is a no-op when signed out", async () => {
  const requests = mockFetch(() => json({}));
  recordMark("parakh-scan-history", product as never);
  assert.equal(requests.length, 0);
  assert.equal(scopedKey("parakh-saved-products"), "parakh-saved-products");
  setMarksScope("user-a");
  assert.equal(scopedKey("parakh-saved-products"), "parakh-saved-products:user-a");
  setMarksScope("user-b");
  assert.notEqual(scopedKey("parakh-saved-products"), "parakh-saved-products:user-a");
});

test("loadMarks claims the legacy browser list once, removes it only after the server accepted it, and refreshes the cache", async () => {
  const api = new ApiClient("https://api.example.test");
  await signedIn(api);
  setMarksScope("user-a");
  localStorage.setItem("parakh-saved-products", JSON.stringify([product, { name: "no barcode" }]));
  const requests = mockFetch((request) => request.url.includes("/me/products/import") ? json({ imported: 1 }) : json({ items: [{ kind: "saved", barcode: "8901", snapshot: product, updated_at: null }] }));
  // the module-level singleton talks to its own base URL; only the paths matter here
  const products = await loadMarks("saved");
  assert.deepEqual(products?.map((item) => item.barcode), ["8901"]);
  assert.equal(localStorage.getItem("parakh-saved-products"), null, "legacy list is claimed once");
  assert.ok(requests.some((request) => request.url.includes("/me/products/import")));
  const imported = JSON.parse(String(requests.find((request) => request.url.includes("/import"))!.body));
  assert.deepEqual(imported.items.map((item: { barcode: string }) => item.barcode), ["8901"], "items without a barcode are not sent");
  assert.ok(localStorage.getItem("parakh-saved-products:user-a"));
});

test("loadMarks keeps the legacy list and reports 'use the cache' when the server is unreachable", async () => {
  setMarksScope("user-a");
  localStorage.setItem("parakh-scan-history", JSON.stringify([product]));
  mockFetch(() => json({ error: { message: "down" } }, 503));
  assert.equal(await loadMarks("history"), null);
  assert.ok(localStorage.getItem("parakh-scan-history"), "not lost if the import did not succeed");
});

test("clearMarksCache removes only the signed-in user's caches", () => {
  setMarksScope("user-a");
  localStorage.setItem(scopedKey("parakh-saved-products"), "[1]");
  setMarksScope("user-b");
  localStorage.setItem(scopedKey("parakh-saved-products"), "[2]");
  clearMarksCache();
  assert.equal(localStorage.getItem("parakh-saved-products:user-b"), null);
  assert.equal(localStorage.getItem("parakh-saved-products:user-a"), "[1]");
});

const extractionInput = { engine: "rapidocr", mode: "label", status: "succeeded" as const, result: {}, candidates: [] };
const file = () => new File([new Uint8Array([1])], "l.png", { type: "image/png" });

test("persistExtraction stores the image privately and links the run to the scan", async () => {
  const requests = mockFetch((request) => request.url.endsWith("/scans") ? json({ id: "scan-9" }, 201) : request.url.endsWith("/images") ? json({ id: "img" }, 201) : json({ id: "run-1", status: "succeeded", candidates: [] }, 201));
  const saved = await persistExtraction(file(), "8901", "draft-1", extractionInput);
  assert.equal(saved.imageStored, true);
  const run = JSON.parse(String(requests.at(-1)!.body));
  assert.equal(run.scan_id, "scan-9");
  assert.equal(run.source.locator, "parakh-scan://scan-9");
});

test("persistExtraction still saves the extraction when the image cannot be stored, and removes the empty scan", async () => {
  const requests = mockFetch((request) => request.url.endsWith("/scans") && request.method === "POST" ? json({ id: "scan-9" }, 201) : request.url.endsWith("/images") ? json({ error: { code: "storage_quota_exceeded", message: "quota" } }, 413) : request.method === "DELETE" ? new Response(null, { status: 204 }) : json({ id: "run-1", status: "succeeded", candidates: [] }, 201));
  const saved = await persistExtraction(file(), null, "draft-1", extractionInput);
  assert.equal(saved.imageStored, false);
  assert.ok(requests.some((request) => request.method === "DELETE" && request.url.endsWith("/scans/scan-9")), "no half-created scan is left behind");
  const run = JSON.parse(String(requests.at(-1)!.body));
  assert.equal(run.scan_id, undefined);
  assert.equal(run.source.locator, "browser-upload://draft-1");
});

test("persistExtraction survives scan creation failing outright", async () => {
  mockFetch((request) => request.url.endsWith("/scans") ? json({ error: { message: "unavailable" } }, 503) : json({ id: "run-2", status: "succeeded", candidates: [] }, 201));
  const saved = await persistExtraction(file(), null, "draft-2", extractionInput);
  assert.equal(saved.id, "run-2");
  assert.equal(saved.imageStored, false);
});

import assert from "node:assert/strict";
import test from "node:test";

import { ApiClient, ApiRequestError } from "../src/api/client.ts";
import { LocalLabelReportRepository } from "../src/lib/labelReports.ts";

type Recorded = { url: string; method: string; headers: Record<string, string>; credentials?: RequestCredentials; body?: unknown };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const session = { user: { id: "u1", email: "a@example.test", role: "user" }, csrf_token: "csrf-token-1" };

function mockFetch(respond: (request: Recorded) => Response) {
  const requests: Recorded[] = [];
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const recorded: Recorded = { url: String(input), method: init?.method ?? "GET", headers: { ...((init?.headers as Record<string, string>) ?? {}) }, credentials: init?.credentials, body: init?.body };
    requests.push(recorded);
    return respond(recorded);
  }) as typeof fetch;
  return requests;
}

test("login keeps the CSRF token in memory and sends it, with credentials, on mutating requests only", async () => {
  const requests = mockFetch((request) => json(request.url.endsWith("/auth/login") ? session : { id: "run-1", status: "succeeded", candidates: [] }));
  const api = new ApiClient("https://api.example.test");
  const user = await api.login("a@example.test", "correct horse battery");
  assert.equal(user.email, "a@example.test");
  await api.createExtraction({ source: { kind: "label_image", locator: "x" }, engine: "e", mode: "m", status: "succeeded", result: {}, candidates: [] });
  await api.getExtraction("run-1");
  const [login, create, read] = requests;
  assert.equal(login.credentials, "include");
  assert.equal(create.credentials, "include");
  assert.equal(create.headers["X-CSRF-Token"], "csrf-token-1");
  assert.equal(read.credentials, "include");
  assert.equal(read.headers["X-CSRF-Token"], undefined, "safe methods do not need the token");
  assert.deepEqual(JSON.parse(String(login.body)), { email: "a@example.test", password: "correct horse battery" });
});

test("the password is never put in a URL or header", async () => {
  const requests = mockFetch(() => json(session));
  await new ApiClient("https://api.example.test").register("a@example.test", "very secret passphrase");
  assert.ok(!requests[0].url.includes("secret"));
  assert.ok(!JSON.stringify(requests[0].headers).includes("secret"));
});

test("currentUser restores a session, and reports signed-out on 401 without throwing", async () => {
  mockFetch(() => json(session));
  const api = new ApiClient("https://api.example.test");
  assert.equal((await api.currentUser())?.id, "u1");
  mockFetch(() => json({ error: { code: "not_authenticated", message: "Sign in to continue." } }, 401));
  assert.equal(await api.currentUser(), null);
});

test("currentUser surfaces real outages instead of pretending the user is signed out", async () => {
  mockFetch(() => json({ error: { code: "internal_error", message: "boom" } }, 503));
  await assert.rejects(new ApiClient("https://api.example.test").currentUser(), /boom/);
});

test("failures carry status and stable code so the UI can react", async () => {
  mockFetch(() => json({ error: { code: "invalid_credentials", message: "The email or password is incorrect." } }, 401));
  await assert.rejects(new ApiClient("https://api.example.test").login("a@example.test", "x"), (error: unknown) => {
    assert.ok(error instanceof ApiRequestError);
    assert.equal(error.status, 401);
    assert.equal(error.code, "invalid_credentials");
    assert.match(error.message, /incorrect/);
    return true;
  });
});

test("logout clears the CSRF token even when the request fails", async () => {
  const api = new ApiClient("https://api.example.test");
  mockFetch(() => json(session));
  await api.login("a@example.test", "pw");
  mockFetch(() => json({ error: { message: "down" } }, 503));
  await assert.rejects(api.logout());
  const requests = mockFetch(() => json({}));
  await api.getExtraction("r");
  await api.submitReview("r", "f", 1).catch(() => undefined);
  assert.equal(requests[1].headers["X-CSRF-Token"], undefined);
});

test("label uploads are credentialed and carry the CSRF token", async () => {
  const api = new ApiClient("https://api.example.test");
  mockFetch(() => json(session));
  await api.login("a@example.test", "pw");
  Object.defineProperty(globalThis, "window", { configurable: true, value: { setTimeout, clearTimeout } });
  const requests = mockFetch(() => json({ state: "extracted", analysis_kind: "extraction_candidate", engine: "e", nutrients: {}, warnings: [] }));
  await api.extractNutrition(new File([new Uint8Array([1])], "label.jpg", { type: "image/jpeg" }));
  assert.equal(requests[0].credentials, "include");
  assert.equal(requests[0].headers["X-CSRF-Token"], "csrf-token-1");
  assert.equal(requests[0].headers["Content-Type"], undefined, "multipart boundary must be set by the browser");
});

test("cached label reports are isolated per signed-in user", () => {
  const store = new Map<string, string>();
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) } });
  Object.defineProperty(globalThis, "crypto", { configurable: true, value: { randomUUID: () => Math.random().toString(16).slice(2) } });
  const repository = new LocalLabelReportRepository();
  repository.setScope("user-a");
  repository.saveExtraction({ barcode: null, originalNutrition: {}, originalIngredients: ["private ocr text"] });
  assert.equal(repository.list().length, 1);
  repository.setScope("user-b");
  assert.deepEqual(repository.list(), [], "another user on the same browser sees nothing");
  repository.setScope("signed-out");
  assert.deepEqual(repository.list(), []);
  repository.setScope("user-a");
  assert.equal(repository.list().length, 1, "the owner's cache is intact");
});

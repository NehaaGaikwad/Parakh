import assert from "node:assert/strict";
import test from "node:test";
import { EVIDENCE_SOURCES } from "../src/lib/evidence.ts";

test("evidence entries retain provenance and do not infer added sugar", () => {
  assert.ok(EVIDENCE_SOURCES.some((source) => source.organization.includes("Food Safety")));
  assert.ok(EVIDENCE_SOURCES.some((source) => source.organization === "World Health Organization"));
  assert.ok(EVIDENCE_SOURCES.some((source) => source.organization.includes("National Institute of Nutrition")));
  for (const source of EVIDENCE_SOURCES) {
    assert.match(source.url, /^https:\/\//);
    assert.ok(source.title && source.organization && source.context && source.publicationOrVersionDate);
  }
  assert.match(EVIDENCE_SOURCES.find((source) => source.id === "who-healthy-diet-sugars")!.context, /not the same as free sugar/);
});

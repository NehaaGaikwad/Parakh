import assert from "node:assert/strict";
import test from "node:test";
import { addDays, adherence, isDue, keyBytes, localDay, nextMeal, words } from "../src/diet/lib.ts";

test("days are counted on the local calendar, across month ends", () => {
  assert.equal(localDay(new Date(2027, 0, 5, 23, 50)), "2027-01-05");
  assert.equal(addDays("2027-02-27", 2), "2027-03-01");
});

test("nothing marked is not the same as zero per cent", () => {
  assert.equal(adherence({ completed: 0, skipped: 0 }), null);
  assert.equal(adherence({ completed: 3, skipped: 1 }), 75);
});

test("the next meal is the first planned one still ahead", () => {
  const meals = [{ time: "08:00", status: "planned" }, { time: "13:00", status: "completed" }, { time: "20:00", status: "planned" }];
  assert.equal(nextMeal(meals, "12:00")?.time, "20:00");
  assert.equal(nextMeal(meals, "21:00"), null);
});

test("typed lists and push keys are parsed", () => {
  assert.deepEqual(words(" okra, brinjal ,, "), ["okra", "brinjal"]);
  assert.deepEqual([...keyBytes("AQID")], [1, 2, 3]);
});

test("a meal is due only once its date and time arrive", () => {
  const now = new Date(2027, 0, 2, 13, 30);
  assert.equal(isDue("2027-01-02", "13:30", now), true);
  assert.equal(isDue("2027-01-02", "20:30", now), false);
  assert.equal(isDue("2027-01-03", "08:00", now), false);
  assert.equal(isDue("2027-01-01", "22:00", now), true);
});

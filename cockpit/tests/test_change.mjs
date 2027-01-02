// node --test cockpit/tests/test_change.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { change } from "../public/js/change.js";

const said = (...args) => {
	const c = change(...args);
	return c && [c.word, c.tone, c.pct === null ? null : Math.round(c.pct), Math.round(c.diff)];
};

test("a rise is good, bad or neither", () => {
	assert.deepEqual(said(112, 100, "up"), ["better", "good", 12, 12]);
	assert.deepEqual(said(112, 100, "down"), ["worse", "bad", 12, 12]);
	assert.deepEqual(said(112, 100, ""), ["more", "", 12, 12]);
	assert.deepEqual(said(88, 100, "up"), ["worse", "bad", 12, -12]);
	assert.deepEqual(said(88, 100, "down"), ["better", "good", 12, -12]);
	assert.deepEqual(said(88, 100, ""), ["less", "", 12, -12]);
});

test("no percentage of nothing, of a loss, or beyond sense", () => {
	assert.deepEqual(said(5, 0, "up"), ["better", "good", null, 5]);
	assert.deepEqual(said(5, -10, "up"), ["better", "good", null, 15]);
	assert.deepEqual(said(5000, 1, "up"), ["better", "good", null, 4999]);
});

test("the same, and nothing to compare", () => {
	assert.deepEqual(said(7, 7, "up"), ["same", "", null, 0]);
	assert.deepEqual(said(10000000.2, 10000000, "up"), ["same", "", null, 0]);
	assert.equal(said(7, null, "up"), null);
	assert.equal(said(null, 7, "up"), null);
});

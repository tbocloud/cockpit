// node --test cockpit/tests/*.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { against, split } from "../public/js/target.js";

const least = { amount: 100, least: true, pace: null, ended: false, steady: false };
const most = { ...least, least: false };
const said = (value, t) => {
	const a = against(value, t);
	return a && [a.word, a.tone, Math.round(a.left)];
};

test("enough, and on pace", () => {
	assert.deepEqual(said(69, { ...least, pace: 75 }), ["behind", "bad", 6]);
	assert.deepEqual(said(80, { ...least, pace: 75 }), ["ahead", "good", 5]);
	assert.deepEqual(said(75, { ...least, pace: 75 }), ["on_pace", "good", 0]);
	assert.deepEqual(said(100, { ...least, pace: 75 }), ["reached", "good", 0]);
	assert.deepEqual(said(5, least), ["short", "", 95]);
});

test("a limit is the other way round", () => {
	assert.deepEqual(said(69, { ...most, pace: 75 }), ["behind", "good", 6]);
	assert.deepEqual(said(80, { ...most, pace: 75 }), ["ahead", "bad", 5]);
	assert.deepEqual(said(120, { ...most, pace: 75 }), ["over", "bad", 20]);
	assert.deepEqual(said(100, { ...most, ended: true }), ["kept", "good", 0]);
});

test("a period that is over, and a figure as of now", () => {
	assert.deepEqual(said(90, { ...least, ended: true }), ["missed", "bad", 10]);
	assert.deepEqual(said(90, { ...least, steady: true }), ["short", "bad", 10]);
	assert.deepEqual(said(90, { ...most, steady: true }), ["below", "good", 10]);
	assert.deepEqual(said(-5, { ...least, pace: 10 }), ["behind", "bad", 15]);
});

test("nothing to say", () => {
	assert.equal(against(5, undefined), null);
	assert.equal(against(null, least), null);
});

test("a split year adds up", () => {
	for (const total of [100, 60000000, 0.05, 1234.56]) {
		const months = split(total);
		assert.equal(months.length, 12);
		assert.equal(Math.round(months.reduce((a, b) => a + b, 0) * 100), Math.round(total * 100));
	}
});

import assert from "node:assert/strict";
import test from "node:test";

import { visit } from "../public/js/visit.js";

test("a message names the dashboard, the figure, the month and the company", () => {
	assert.deepEqual(visit("finance:revenue:2041-08:ACME: North", "2041-08-11"), { key: "finance", figure: "revenue", period: "month", company: "ACME: North" });
	assert.deepEqual(visit("finance:revenue:2041-08:", "2041-08-31"), { key: "finance", figure: "revenue", period: "month", company: "" });
});

test("read later, it still leads to its own month, or to none", () => {
	assert.equal(visit("finance:revenue:2041-08:", "2041-09-01").period, "last_month");
	assert.equal(visit("finance:revenue:2040-12:", "2041-01-03").period, "last_month");
	assert.equal(visit("finance:revenue:2041-08:", "2041-10-01").period, "");
	assert.equal(visit("finance:revenue:2040-08:", "2041-08-11").period, "");
});

test("anything else is no visit", () => {
	for (const text of [null, undefined, "", "1", "finance:revenue", "finance:revenue:month:"]) assert.equal(visit(text, "2041-08-11"), null);
});

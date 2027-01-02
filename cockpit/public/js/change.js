// How a figure compares with the earlier one. null: there is nothing fair to say.
// good: "up" or "down" when a rise is good or bad, "" when it is neither.
export function change(value, before, good) {
	if (value === null || value === undefined || before === null || before === undefined) return null;
	const diff = value - before;
	const share = before > 0 ? (Math.abs(diff) / before) * 100 : null;
	// what would be shown as 0.0% is no change
	if (Math.abs(diff) < 0.005 || (share !== null && share < 0.05)) return { diff: 0, word: "same", tone: "", pct: null };
	const up = diff > 0;
	const tone = good ? ((good === "up") === up ? "good" : "bad") : "";
	const word = tone ? { good: "better", bad: "worse" }[tone] : up ? "more" : "less";
	// a share of nothing, or of a loss, means nothing; neither does one of several thousand percent
	return { diff, word, tone, pct: share !== null && share < 1000 ? share : null };
}

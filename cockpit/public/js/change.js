// How a figure compares with the earlier one. null: there is nothing fair to say.
// good: "up" or "down" when a rise is good or bad, "" when it is neither.
export function change(value, before, good) {
	if (value === null || value === undefined || before === null || before === undefined) return null;
	const diff = value - before;
	if (Math.abs(diff) < 0.005) return { diff: 0, word: "same", tone: "", pct: null };
	const up = diff > 0;
	const tone = good ? ((good === "up") === up ? "good" : "bad") : "";
	const word = tone ? { good: "better", bad: "worse" }[tone] : up ? "more" : "less";
	// a share of nothing, or of a loss, means nothing; neither does one of several thousand percent
	const pct = before > 0 ? (Math.abs(diff) / before) * 100 : null;
	return { diff, word, tone, pct: pct !== null && pct < 1000 ? pct : null };
}

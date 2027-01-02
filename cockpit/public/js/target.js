// How a figure stands against its target. null: there is nothing to say.
// t: amount, least (else it is a limit), pace (where it should be by now, or null), ended, steady (holds at any time).
export function against(value, t) {
	if (!t || value === null || value === undefined) return null;
	const pct = (value / t.amount) * 100;
	const say = (word, tone, left = 0) => ({ word, tone, left: Math.abs(left), pct, mark: t.pace === null ? null : (t.pace / t.amount) * 100 });
	const rest = t.amount - value;
	if (t.least) {
		if (rest <= 0) return say("reached", "good");
		if (t.ended) return say("missed", "bad", rest);
		if (t.pace === null) return say("short", t.steady ? "bad" : "", rest);
	} else {
		if (rest < 0) return say("over", "bad", rest);
		if (t.ended) return say("kept", "good");
		if (t.pace === null) return say("below", t.steady ? "good" : "", rest);
	}
	const lead = value - t.pace;
	// what would be shown as nothing is on pace
	if (Math.abs(lead) < 0.005 || Math.abs(lead) < t.amount * 0.0005) return say("on_pace", "good");
	return say(lead > 0 ? "ahead" : "behind", lead > 0 === t.least ? "good" : "bad", lead);
}

// A year split evenly over its months, to the cent; the last month takes what is left.
export function split(total, n = 12) {
	const cents = Math.round(total * 100);
	const each = Math.floor(cents / n);
	return Array.from({ length: n }, (_, i) => (i < n - 1 ? each : cents - each * (n - 1)) / 100);
}

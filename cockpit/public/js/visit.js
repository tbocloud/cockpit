// A message leads to a figure: ?cockpit=<dashboard>:<figure>:<month>:<company>. A company may have a colon in its name.
// `today`: 2041-08-11. A month that no period shows any more leaves the reader's own.
export function visit(text, today) {
	const [key, figure, month, ...company] = String(text || "").split(":");
	if (!key || !figure || !/^\d{4}-\d\d$/.test(month)) return null;
	const [year, now] = today.split("-").map(Number);
	const ago = (year - Number(month.slice(0, 4))) * 12 + now - Number(month.slice(5));
	return { key, figure, period: { 0: "month", 1: "last_month" }[ago] || "", company: company.join(":") };
}

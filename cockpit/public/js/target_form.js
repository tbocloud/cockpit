import { split } from "./target";

// The form of a target. `where`: key, figure, company and period, as the server wants them. `done` runs after a change.
export async function target_form(where, month_long, done) {
	const { message: t } = await frappe.call({ method: "cockpit.api.target", args: where });
	const unit = t.fmt === "money" ? t.currency : { pct: "%", hours: __("hours"), days: __("days") }[t.fmt] || "";
	const named = (label) => (unit ? `${label} (${unit})` : label);
	const sum = () => t.months.reduce((all, _, i) => all + flt(dialog.get_value(`m${i}`)), 0);
	let settled = flt(t.amount); // the amount to which the months belong
	let busy = false; // a value that the form sets itself must not set the others again
	const alone = async (run) => {
		if (busy) return;
		busy = true;
		await run();
		settled = flt(dialog.get_value("amount"));
		busy = false;
	};
	const fields = [
		{
			fieldname: "direction",
			fieldtype: "Select",
			label: __("The figure should be"),
			options: [
				{ value: "At least", label: __("At least") },
				{ value: "At most", label: __("At most") },
			],
			default: t.direction,
			read_only: t.good ? 1 : 0,
		},
		{
			fieldname: "amount",
			fieldtype: "Float",
			label: named(t.months ? __("For the year") : __("Amount")),
			default: t.amount,
			reqd: 1,
			description: t.months ? __("Split evenly over the months. You can then change each month.") : __("Holds until it is changed."),
			onchange: () =>
				t.months &&
				alone(async () => {
					const total = flt(dialog.get_value("amount"));
					// leaving the field unchanged must not level months that were set one by one
					if (Math.abs(total - sum()) < 0.005) return;
					await dialog.set_values(Object.fromEntries(split(total).map((v, i) => [`m${i}`, v])));
				}),
		},
	];
	t.months?.forEach(({ month, amount }, i) => {
		if (i % 4 === 0) fields.push({ fieldtype: i ? "Column Break" : "Section Break" });
		fields.push({
			fieldname: `m${i}`,
			fieldtype: "Float",
			label: month_long(month),
			default: amount,
			onchange: () => alone(() => dialog.set_value("amount", flt(sum(), 2))),
		});
	});
	// saved with the keyboard, the months may not have followed the amount yet
	const months = (v) => (Math.abs(flt(v.amount) - settled) < 0.005 ? t.months.map((_, i) => flt(v[`m${i}`])) : split(flt(v.amount)));
	const send = async (method, more) => {
		await frappe.call({ method: `cockpit.api.${method}`, args: { ...where, ...more }, freeze: true });
		dialog.hide();
		done();
	};
	const dialog = new frappe.ui.Dialog({
		title: [__("Target"), t.label, t.company].filter(Boolean).join(" · "),
		fields,
		primary_action_label: __("Save"),
		primary_action: (v) =>
			send("set_target", { direction: v.direction || t.direction, ...(t.months ? { months: months(v) } : { amount: v.amount }) }),
		...(t.exists ? { secondary_action_label: __("Remove"), secondary_action: () => send("remove_target") } : {}),
	});
	dialog.show();
}

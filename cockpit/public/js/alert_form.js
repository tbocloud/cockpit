// The form of a reader's own alert. `where`: key, figure and company, as the server wants them. `done` runs after a change.
export async function alert_form(where, done) {
	const { message: a } = await frappe.call({ method: "cockpit.api.alert", args: where });
	const esc = (v) => frappe.utils.escape_html(String(v ?? ""));
	const unit = a.fmt === "money" ? a.currency : { pct: "%", hours: __("hours"), days: __("days") }[a.fmt] || "";
	const month = a.kind === "sum";
	const least = a.target?.least;
	const off = month
		? a.target && !least
			? __("When this month is 10% or more above its pace, or passes the limit")
			: __("When this month is 10% or more behind the target")
		: a.target && !least
		? __("When it is over its limit")
		: __("When it is below its target");
	const notes = [
		a.no_check && __("The daily check does not run now, because the scheduler of this site is off."),
		a.no_bell && __("You have switched off notifications in your notification settings, so nothing will arrive."),
	].filter(Boolean);
	const send = async (method, more) => {
		await frappe.call({ method: `cockpit.api.${method}`, args: { ...where, ...more }, freeze: true });
		dialog.hide();
		done();
	};
	const dialog = new frappe.ui.Dialog({
		title: [__("Tell me"), a.label, a.company].filter(Boolean).join(" · "),
		fields: [
			...(notes.length ? [{ fieldname: "notes", fieldtype: "HTML", options: notes.map((n) => `<div class="alert alert-warning">${esc(n)}</div>`).join("") }] : []),
			{
				fieldname: "off_target",
				fieldtype: "Check",
				label: off,
				default: a.off_target ? 1 : 0,
				// what was chosen while there was a target can still be taken back
				read_only: a.target || a.off_target ? 0 : 1,
				description: a.target ? "" : __("You see no target for this figure. Until there is one, nothing is said about it."),
			},
			{
				fieldname: "direction",
				fieldtype: "Select",
				label: __("Or by an amount of your own"),
				options: [
					{ value: "", label: __("No") },
					{ value: "Above", label: month ? __("When this month passes") : __("When it is above") },
					{ value: "Below", label: month ? __("When a whole month stayed below") : __("When it is below") },
				],
				default: a.direction,
			},
			{
				fieldname: "amount",
				fieldtype: "Float",
				label: unit ? `${__("Amount")} (${unit})` : __("Amount"),
				default: a.amount,
				depends_on: "direction",
				mandatory_depends_on: "direction",
			},
			{
				fieldname: "email",
				fieldtype: "Check",
				label: __("Also by e-mail"),
				default: a.email ? 1 : 0,
				description: a.no_mail ? __("No e-mail can be sent now: this site has no outgoing e-mail account, or you have switched off e-mail notifications.") : "",
			},
			{
				fieldname: "about",
				fieldtype: "HTML",
				options: `<p class="text-muted small">${esc(__("Checked every morning. You are told once, not again each day while it stays so."))} <a href="/desk/cockpit-alert">${esc(__("All my alerts"))}</a></p>`,
			},
		],
		primary_action_label: __("Save"),
		primary_action: (v) => {
			if (!v.off_target && !v.direction) return frappe.msgprint(__("Choose when you want to be told."));
			return send("set_alert", { off_target: v.off_target ? 1 : 0, direction: v.direction || "", amount: v.direction ? flt(v.amount) : null, email: v.email ? 1 : 0 });
		},
		...(a.exists ? { secondary_action_label: __("Remove"), secondary_action: () => send("remove_alert") } : {}),
	});
	dialog.$wrapper.on("click", 'a[href="/desk/cockpit-alert"]', () => dialog.hide());
	dialog.show();
}

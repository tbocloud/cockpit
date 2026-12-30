"""Which dashboards exist on this site, and who sees which one where.

An app adds its own dashboards with a hook that names a list of ``dashboard(...)`` entries:

	cockpit_dashboards = ["my_app.cockpit.DASHBOARDS"]

A workspace shows one dashboard. When several want the same workspace, the one of the client's own app
comes before the standard ones, and the first that the reader may open is shown."""

import frappe

STANDARD = "cockpit"


def dashboard(key, title, make, on=(), needs=(), subtitle="", roles=(), branded=False) -> dict:
	"""make	dotted path of a function that takes a ``cockpit.board.Board`` and returns kpis, trend, donut, panels
	on	workspaces that show it
	needs	doctypes that must exist, or {doctype: [fields other apps add]}. The reader must be able to read the first.
	roles	who sees it at first; later changed in the Cockpit Dashboard record
	branded	the brand, or the company's name, stands before the title"""
	return {
		"key": key,
		"title": title,
		"subtitle": subtitle,
		"make": make,
		"on": list(on),
		"needs": needs if isinstance(needs, dict) else dict.fromkeys(needs, ()),
		"roles": list(roles),
		"branded": branded,
		"app": make.split(".")[0],
	}


def dashboards() -> dict:
	"""The dashboards whose doctypes exist on this site: the client's own first, then the standard ones."""
	entries = [d for path in frappe.get_hooks("cockpit_dashboards") for d in frappe.get_attr(path)]
	entries.sort(key=lambda d: d["app"] == STANDARD)
	return {d["key"]: d for d in entries if _fits(d["needs"])}


def _fits(needs) -> bool:
	return all(
		frappe.db.exists("DocType", doctype) and all(frappe.get_meta(doctype).has_field(f) for f in fields)
		for doctype, fields in needs.items()
	)


def for_reader() -> dict:
	"""{key: entry} of the dashboards that this user may see, with the site's own words and workspaces."""
	records = {
		r.name: r
		for r in frappe.get_all(
			"Cockpit Dashboard", filters={"enabled": 1}, fields=["name", "custom_title", "custom_subtitle"]
		)
	}
	roles, on = {}, {}
	for row in frappe.get_all(
		"Has Role", filters={"parenttype": "Cockpit Dashboard"}, fields=["parent", "role"]
	):
		roles.setdefault(row.parent, set()).add(row.role)
	for row in frappe.get_all(
		"Cockpit Dashboard Workspace", fields=["parent", "workspace"], order_by="parent, idx"
	):
		on.setdefault(row.parent, []).append(row.workspace)
	mine = set(frappe.get_roles())
	out = {}
	for key, entry in dashboards().items():
		record = records.get(key)
		if not record or (
			roles.get(key) and not roles[key] & mine and frappe.session.user != "Administrator"
		):
			continue
		main = next(iter(entry["needs"]), None)
		if main and not frappe.has_permission(main, "read"):
			continue
		out[key] = {
			**entry,
			"title": record.custom_title or entry["title"],
			"subtitle": record.custom_subtitle or entry["subtitle"],
			"on": on.get(key, []),
		}
	return out


def placement() -> dict:
	"""{workspace: key} for this user."""
	out = {}
	for key, entry in for_reader().items():
		for workspace in entry["on"]:
			out.setdefault(workspace, key)
	return out

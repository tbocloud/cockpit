"""Keeps one Cockpit Dashboard record and one Custom HTML Block for every dashboard of this site.

Runs after install and after every migrate, so the dashboards of an app that is added later come by themselves.
What the site changed (shown or not, roles, workspaces, words) stays."""

import frappe

from cockpit.registry import dashboards
from cockpit.targets import ROLE

HTML = '<div class="tb"><div class="wait"></div></div>'
SCRIPT = 'frappe.require("cockpit.bundle.js", () => cockpit.mount(root_element, "{key}"));'


def block_name(key: str) -> str:
	return f"Cockpit {key}"


def sync(app=None):
	if not frappe.db.exists("Role", ROLE):
		frappe.new_doc("Role", role_name=ROLE, desk_access=1).insert(ignore_permissions=True)
	found = dashboards()
	for key, entry in found.items():
		_record(key, entry)
		_block(key)
	for key in frappe.get_all("Cockpit Dashboard", pluck="name"):
		if key not in found:
			_remove(key)


def _record(key, entry):
	if frappe.db.exists("Cockpit Dashboard", key):
		now = frappe.db.get_value("Cockpit Dashboard", key, ["title", "app"], as_dict=True)
		if now != {"title": entry["title"], "app": entry["app"]}:
			frappe.db.set_value("Cockpit Dashboard", key, {"title": entry["title"], "app": entry["app"]})
		return
	doc = frappe.new_doc("Cockpit Dashboard", title=entry["title"], app=entry["app"], enabled=1)
	doc.set("workspaces", [{"workspace": w} for w in entry["on"] if frappe.db.exists("Workspace", w)])
	doc.set("roles", [{"role": r} for r in entry["roles"] if frappe.db.exists("Role", r)])
	doc.insert(ignore_permissions=True, set_name=key)


def _block(key):
	name, values = (
		block_name(key),
		{"html": HTML, "script": SCRIPT.format(key=key), "style": "", "private": 0},
	)
	if not frappe.db.exists("Custom HTML Block", name):
		frappe.new_doc("Custom HTML Block", **values).insert(ignore_permissions=True, set_name=name)
		return
	doc = frappe.get_doc("Custom HTML Block", name)
	if any(doc.get(field) != value for field, value in values.items()):
		doc.update(values)
		doc.save(ignore_permissions=True)


def _remove(key):
	frappe.db.delete("Workspace Custom Block", {"custom_block_name": block_name(key)})
	for doctype, name in (("Custom HTML Block", block_name(key)), ("Cockpit Dashboard", key)):
		if frappe.db.exists(doctype, name):
			frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)


def before_uninstall():
	frappe.db.delete("Has Role", {"role": ROLE})
	frappe.delete_doc("Role", ROLE, ignore_permissions=True, force=True, ignore_missing=True)
	for key in frappe.get_all("Cockpit Dashboard", pluck="name"):
		_remove(key)

"""Shows the dashboards at the top of their workspaces while the desk loads. No workspace is ever changed."""

import json

import frappe
from frappe.desk import desktop

from cockpit.registry import placement
from cockpit.setup import block_name

METHOD = "frappe.desk.desktop.get_desktop_page"


def extend_bootinfo(bootinfo):
	if frappe.session.user == "Guest":
		return
	settings = frappe.get_cached_doc("Cockpit Settings")
	bootinfo.cockpit = {
		"accent": settings.accent or "",
		"theme": (settings.theme or "Auto").lower(),
		"refresh": max(settings.refresh_every or 60, 30),
		"manager": "System Manager" in frappe.get_roles(),
	}
	places = placement()
	for page in (bootinfo.get("workspaces") or {}).get("pages") or []:
		if page.get("public") and page.get("name") in places:
			page["content"] = _with_block(page.get("content"), block_name(places[page["name"]]))


def _with_block(content, block):
	try:
		blocks = json.loads(content or "[]")
	except ValueError:
		return content
	if any(b.get("data", {}).get("custom_block_name") == block for b in blocks):
		return content
	new = {"id": frappe.scrub(block), "type": "custom_block", "data": {"custom_block_name": block, "col": 12}}
	return json.dumps([new, *blocks])


@frappe.whitelist()
@frappe.read_only()
def get_desktop_page(page: str):
	"""Frappe's own, or the version of an app before us, and the block of this workspace's dashboard."""
	result = _before_us()(page)
	try:
		key = placement().get(json.loads(page).get("name"))
	except ValueError, AttributeError:
		return result
	if result and key:
		items = result.setdefault("custom_blocks", {}).setdefault("items", [])
		block = block_name(key)
		if not any(i.get("custom_block_name") == block for i in items):
			items.insert(
				0, frappe._dict(custom_block_name=block, label=block, doctype="Workspace Custom Block")
			)
	return result


def _before_us():
	ours = f"{__name__}.get_desktop_page"
	others = frappe.get_hooks("override_whitelisted_methods", {}).get(METHOD, [])
	before = others[: others.index(ours)] if ours in others else []
	return frappe.get_attr(before[-1]) if before else desktop.get_desktop_page

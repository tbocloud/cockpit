import frappe

from cockpit.board import Board
from cockpit.registry import for_reader


@frappe.whitelist()
@frappe.read_only()
def get(key: str, company: str | None = None) -> dict | None:
	"""Everything one dashboard shows; None when it is switched off or not for this reader."""
	entry = for_reader().get(key)
	if not entry:
		return None
	board = Board(company)
	made = frappe.get_attr(entry["make"])(board)
	title = entry["title"]
	if entry["branded"]:
		brand = frappe.db.get_single_value("Cockpit Settings", "brand")
		names = [c.name for c in board.companies]
		brand = brand or (board.selected if len(names) == 1 or board.company else "")
		title = f"{brand} · {title}" if brand else title
	return {
		"title": title,
		"subtitle": entry["subtitle"],
		"companies": [{"name": c.name, "abbr": c.abbr} for c in board.companies],
		"company": board.selected,
		"currency": board.currency,
		"warning": made.get("warning"),
		"link": made.get("link"),
		"kpis": [k for k in made.get("kpis", []) if k],
		"trend": made.get("trend"),
		"donut": made.get("donut"),
		"panels": [p for p in made.get("panels", []) if p],
	}

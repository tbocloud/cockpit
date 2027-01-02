import frappe

from cockpit.board import Board
from cockpit.registry import for_reader


@frappe.whitelist()
@frappe.read_only()
def get(
	key: str,
	company: str | None = None,
	period: str | None = None,
	compare: str | None = None,
	fresh: bool = False,
) -> dict | None:
	"""Everything one dashboard shows; None when it is switched off or not for this reader.

	`fresh`: read everything from the database, also what was added up a moment ago."""
	entry = for_reader().get(key)
	if not entry:
		return None
	board = Board(company, period, compare, fresh)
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
		"period": _period(board) if board.follows else None,
		"age": board.shared.age,
		"warning": made.get("warning"),
		"link": made.get("link"),
		"kpis": [k for k in made.get("kpis", []) if k],
		"trend": made.get("trend"),
		"donut": made.get("donut"),
		"panels": [p for p in made.get("panels", []) if p],
	}


def _period(board) -> dict:
	(start, end), (first, last) = board.dates, board.before
	return {
		"choice": board.choice,
		"compare": board.compare,
		"start": str(start),
		"end": str(end),
		"from": str(first),
		"to": str(last),
	}

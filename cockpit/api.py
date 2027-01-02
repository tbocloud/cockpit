import frappe
from frappe import _
from frappe.utils import add_months, flt, nowdate

from cockpit import alerts
from cockpit.board import Board
from cockpit.cockpit.doctype.cockpit_target.cockpit_target import MONTHS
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
	mine = alerts.of_reader(board.selected)
	for tile in made.get("kpis", []):
		if tile and tile.get("figure"):
			tile["alert"] = tile["figure"] in mine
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


@frappe.whitelist()
@frappe.read_only()
def why(
	key: str,
	figure: str,
	by: str | None = None,
	company: str | None = None,
	period: str | None = None,
	compare: str | None = None,
) -> dict:
	"""What moved a figure, by one of the dimensions on its tile; the first one when `by` is not among them."""
	board, tile = _tile(key, figure, company, period, compare)
	if not (tile and tile.get("why")):
		raise frappe.PermissionError(_("Nothing can be said about this figure."))
	cause = board.causes[figure]
	by = by if by in cause.dimensions else cause.dimensions[0]
	return {"label": tile["label"], "fmt": tile["fmt"], "by": by, "dimensions": tile["why"], **cause.why(by)}


@frappe.whitelist()
@frappe.read_only()
def target(key: str, figure: str, company: str | None = None, period: str | None = None) -> dict:
	"""What the form shows: the target of a figure, in the financial year of the chosen period."""
	board, tile, steady = _figure(key, figure, company, period)
	name = _target_name(board, figure, steady)
	doc = frappe.get_doc("Cockpit Target", name) if name else frappe._dict()
	return {
		"label": tile["label"],
		"fmt": tile["fmt"],
		"good": tile["good"],
		"company": board.selected,
		"currency": board.currency,
		"exists": bool(name),
		"direction": doc.direction or ("At most" if tile["good"] == "down" else "At least"),
		"amount": doc.amount,
		"months": None
		if steady
		else [
			{"month": str(add_months(board.targets.year, n))[:7], "amount": flt(doc.get(field))}
			for n, field in enumerate(MONTHS)
		],
	}


@frappe.whitelist(methods=["POST"])
def set_target(
	key: str,
	figure: str,
	direction: str,
	company: str | None = None,
	period: str | None = None,
	amount: float | None = None,
	months: list | str | None = None,
) -> None:
	"""`months`: twelve amounts for a figure over a period; `amount` for any other."""
	board, tile, steady = _figure(key, figure, company, period)
	months = frappe.parse_json(months)  # frappe.call sends a list as text
	if direction not in ("At least", "At most") or (not steady and len(months or ()) != len(MONTHS)):
		frappe.throw(_("The target is not complete."))
	if tile["good"]:  # more is good or bad by itself
		direction = "At most" if tile["good"] == "down" else "At least"
	name = _target_name(board, figure, steady)
	doc = frappe.get_doc("Cockpit Target", name) if name else frappe.new_doc("Cockpit Target")
	doc.update(
		{
			"figure": figure,
			"label": tile["label"],
			"company": board.targets.companies[0],
			"direction": direction,
			"year_start": None if steady else board.targets.year,
		}
	)
	doc.update(
		{"amount": flt(amount)} if steady else {m: flt(v) for m, v in zip(MONTHS, months, strict=True)}
	)
	doc.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def remove_target(key: str, figure: str, company: str | None = None, period: str | None = None) -> None:
	board, _tile, steady = _figure(key, figure, company, period)
	if name := _target_name(board, figure, steady):
		frappe.delete_doc("Cockpit Target", name, ignore_permissions=True)


@frappe.whitelist()
@frappe.read_only()
def alert(key: str, figure: str, company: str | None = None) -> dict:
	"""What the form shows: this reader's own alert for a figure."""
	board, tile = _watched(key, figure, company)
	doc = alerts.find(figure, board.selected) or frappe._dict()
	goal = tile.get("target")
	return {
		"label": tile["label"],
		"fmt": tile["fmt"],
		"kind": tile["kind"],
		"company": alerts.company_name(board.selected),
		"currency": board.currency,
		"target": {"least": goal["least"]} if goal else None,
		"exists": bool(doc),
		"off_target": bool(doc.off_target) if doc else bool(goal),
		"direction": doc.direction or "",
		"amount": doc.amount if doc.direction else None,
		"email": bool(doc.email) if doc else True,
		**alerts.silent_for(frappe.session.user),
	}


@frappe.whitelist(methods=["POST"])
def set_alert(
	key: str,
	figure: str,
	company: str | None = None,
	off_target: bool = False,
	direction: str | None = None,
	amount: float | None = None,
	email: bool = False,
) -> None:
	board, tile = _watched(key, figure, company)
	doc = alerts.find(figure, board.selected) or frappe.new_doc("Cockpit Alert")
	doc.update(
		{
			"user": frappe.session.user,
			"figure": figure,
			"label": tile["label"],
			"company": board.selected or "",
			"dashboard": key,
			"off_target": off_target,
			"direction": direction or "",
			"amount": amount if direction else 0,
			"currency": board.currency if tile["fmt"] == "money" else "",
			"email": email,
			# it starts afresh
			"since": nowdate(),
			"told": "{}",
		}
	)
	doc.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def remove_alert(figure: str, company: str | None = None) -> None:
	"""Also for a figure that the reader no longer sees."""
	if doc := alerts.find(figure, company):
		doc.delete(ignore_permissions=True)


def _watched(key, figure, company) -> tuple:
	"""The board and the tile for this month, which is what an alert looks at."""
	board, tile = _tile(key, figure, company, "month")
	if not tile:
		raise frappe.PermissionError(_("You cannot set an alert for this figure."))
	return board, tile


def _figure(key, figure, company, period) -> tuple:
	"""The board, the tile and the kind of its target, if this reader sees the figure and may set a target for it."""
	board, tile = _tile(key, figure, company, period)
	if not (tile and tile.get("can_target")):
		raise frappe.PermissionError(_("You cannot set a target for this figure."))
	return board, tile, tile["steady"]


def _tile(key, figure, company, period, compare=None) -> tuple:
	"""The board and the tile of a figure as this reader sees it; None for what is not there."""
	entry = for_reader().get(key)
	if not entry:
		return None, None
	board = Board(company, period, compare)
	# the board takes another company when this one is not for the reader
	if company and company != board.selected:
		return None, None
	tiles = frappe.get_attr(entry["make"])(board).get("kpis", [])
	return board, next((t for t in tiles if t and t.get("figure") == figure), None)


def _target_name(board, figure, steady) -> str | None:
	return frappe.db.get_value(
		"Cockpit Target",
		{
			"figure": figure,
			"company": board.targets.companies[0],
			"year_start": ["is", "not set"] if steady else board.targets.year,
		},
	)

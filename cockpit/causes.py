"""What moved a figure between two spans of dates. Plain addition: it says what moved, never the reason behind it.

The part of each member of a dimension (a customer, an item, a branch) is its own difference. The largest are named;
the rest is "All others", so the parts always add up to the change on the tile."""

import frappe
from frappe import _
from frappe.utils import flt

from cockpit.shared import Shared
from cockpit.targets import is_sum

ITEM = "item"  # a dimension of the lines, not of the document
SHOWN = 5  # the members named in each direction
NET, TOTAL, TAXES = "base_net_total", "base_grand_total", "base_total_taxes_and_charges"
LABELS = {"party": "party_name"}  # the name of a member that no link gives
WORDS = {"utm_source": "Source", "lead_owner": "Owner"}


class Cause:
	"""A figure of a dashboard, as `Board.kpi` was told it."""

	def __init__(self, board, tile, doctype, filters, field, date, agg, why):
		self.board, self.tile, self.doctype = board, tile, doctype
		self.filters, self.field, self.date = filters, field, date
		self.dimensions = [by for by in why if self._offered(by)] if is_sum(tile["fmt"], agg) else []

	def _offered(self, by) -> bool:
		b = self.board
		if by != ITEM:
			return b.readable(self.doctype, by)
		return (
			self.field in (NET, TOTAL)
			and b.readable(self.doctype, "company", *([TAXES] if self.field == TOTAL else []))
			and b.readable(
				f"{self.doctype} Item", "item_code", "item_name", "base_net_amount", parent=self.doctype
			)
		)

	def named(self) -> list:
		meta = frappe.get_meta(self.doctype)
		return [
			{"by": by, "label": _("Item") if by == ITEM else _(WORDS.get(by) or meta.get_label(by))}
			for by in self.dimensions
		]

	def why(self, by) -> dict:
		# All of it afresh: a change added up a minute ago and members added up now would leave a new invoice to "All
		# others". The tile gets the new figures too, because they are left in the cache.
		b = self.board
		b.shared = Shared(fresh=True)
		value, earlier = (
			b.total(self.doctype, self._within(span), self.field) for span in (b.dates, b.before)
		)
		change = flt(value - earlier, 2)
		now, before = (self._members(by, span) for span in (self.board.dates, self.board.before))
		moved = []
		for key in {**now, **before}:
			diff = flt(now.get(key, (0,))[0] - before.get(key, (0,))[0], 2)
			if diff:
				moved.append((diff, key))
		moved.sort(key=lambda m: (-abs(m[0]), str(m[1])))
		up = [m for m in moved if m[0] > 0][:SHOWN]
		down = [m for m in moved if m[0] < 0][:SHOWN]
		names = {key: name for members in (before, now) for key, (_v, name) in members.items() if name}
		if by not in (ITEM, *LABELS):
			names.update(self.board._names(self.doctype, by, [key for _diff, key in up + down if key]))

		def part(diff, key):
			span = self.board.dates if key in now else self.board.before
			return {
				"label": (names.get(key) or _(str(key))) if key else _("Not set"),
				"value": diff,
				"route": self._route(by, key, span),
			}

		taxes = self._taxes() if by == ITEM and self.field == TOTAL else 0
		return {
			"change": change,
			"up": [part(*m) for m in up],
			"down": [part(*m) for m in down],
			"taxes": taxes,
			"others": flt(change - taxes - sum(diff for diff, _key in up + down), 2),
		}

	def _within(self, span) -> dict:
		from cockpit.board import between

		return {**self.filters, self.date: between(*span)}

	def _members(self, by, span) -> dict:
		"""{member: (amount, name)}; None is the member of the documents without one."""
		b = self.board
		if by == ITEM:
			rows = b.lines(
				self.doctype,
				self._within(span),
				"line.item_code as k, max(line.item_name) as label, sum(line.base_net_amount) as v",
				"line.item_code",
			)
		else:
			label = LABELS.get(by)
			label = label if label and b.readable(self.doctype, label) else None
			rows = b.group(self.doctype, self._within(span), self.field, [by], label=label)
		out = {}
		for row in rows:
			key = row.get("k" if by == ITEM else by) or None
			had = out.get(key, (0, None))
			out[key] = (had[0] + flt(row.v), row.get("label") or had[1])
		return out

	def _taxes(self) -> float:
		now, before = (
			self.board.total(self.doctype, self._within(span), TAXES) or 0
			for span in (self.board.dates, self.board.before)
		)
		return flt(now - before, 2)

	def _route(self, by, key, span) -> dict:
		field = f"{self.doctype} Item.item_code" if by == ITEM else by
		route = self.board.route(self.doctype, self._within(span))
		return {**route, "filters": {**route["filters"], field: key or ["is", "not set"]}}

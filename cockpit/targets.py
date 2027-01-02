"""What a figure should reach, or stay under.

A target belongs to a figure and a whole company. It comes only with the figure itself, and only for a reader who
sees all documents of that company: a part against the whole would be wrong, and would tell too much."""

from calendar import monthrange
from functools import cached_property

import frappe
from frappe.permissions import get_user_permissions
from frappe.utils import add_months, flt, getdate

from cockpit.cockpit.doctype.cockpit_target.cockpit_target import MONTHS as FIELDS
from cockpit.period import MONTHS, year_start

ROLE = "Cockpit Target Manager"


def may_set() -> bool:
	return bool({ROLE, "System Manager"}.intersection(frappe.get_roles()))


def is_sum(fmt, agg) -> bool:
	"""Not a rate or an average, which cannot be added up over months or companies."""
	return fmt != "pct" and agg in ("SUM", "COUNT")


class Targets:
	def __init__(self, board):
		self.board = board
		self._whole = {}

	@cached_property
	def companies(self) -> list:
		"""The companies whose targets count here; "" on a site without companies, none when it is not clear."""
		b = self.board
		if b.all_companies:
			return [c.name for c in b.companies if c.name != b.selected]
		if b.selected:
			return [b.selected]
		every = self.every_company
		return every if len(every) == 1 else [] if every else [""]

	@cached_property
	def every_company(self) -> list:
		from cockpit.board import _every_company

		return _every_company()

	@cached_property
	def rows(self) -> dict:
		"""{(figure, company): [targets]}, the oldest year first."""
		out = {}
		for row in frappe.get_all(
			"Cockpit Target",
			filters={"company": ["in", self.companies]},
			fields=["name", "figure", "company", "direction", "amount", "year_start", *FIELDS],
			order_by="year_start",
			limit=0,
		):
			out.setdefault((row.figure, row.company or ""), []).append(row)
		return out

	@cached_property
	def year(self):
		"""The first day of the financial year in which the chosen period begins, for one company."""
		return year_start(self.board.dates[0], [c for c in self.companies if c])

	def about(self, key, doctype, date, fmt, agg) -> dict:
		"""What a tile says about its target: `target`, if there is one, and `can_target`, if this reader may set it."""
		every = self.board.all_companies
		one = len(self.companies) == 1 and not every
		adds_up = is_sum(fmt, agg)
		steady = not date or not adds_up  # one amount that holds until it is changed
		can = one and may_set() and (steady or self.year.day == 1)
		target = None
		if self.companies and (adds_up or not every):
			target = self.target(key, steady, fmt == "money")
		if not (can or target) or not self.sees_all(doctype):
			return {}
		return {
			**({"target": target} if target else {}),
			**({"can_target": True, "steady": steady} if can else {}),
		}

	def target(self, key, steady, money) -> dict | None:
		b = self.board
		months, pace, directions = self._months(), None, set()
		total = by_now = 0
		for company in self.companies:
			rows = [r for r in self.rows.get((key, company), ()) if bool(r.year_start) != steady]
			rate = b.rates[company] if money and b.rates else 1
			if steady:
				amounts = {"": (rows[0].amount, rows[0].direction)} if rows else {}
				wanted = [""]
			else:
				amounts = {
					str(add_months(getdate(r.year_start), n))[:7]: (flt(r[field]), r.direction)
					for r in rows
					for n, field in enumerate(FIELDS)
				}
				wanted = months
			if not wanted or any(month not in amounts for month in wanted):
				return None
			directions.update(amounts[month][1] for month in wanted)
			total += rate * sum(amounts[month][0] for month in wanted)
			by_now += rate * sum(amounts[month][0] * self._share(month) for month in wanted if month)
		if len(directions) != 1 or total <= 0:
			return None
		ended = not steady and b.choice.startswith("last_")
		if not steady and not ended and getdate(b.today) > b.dates[0]:
			pace = flt(by_now, 2)
		return {
			"amount": flt(total, 2),
			"least": directions == {"At least"},
			"pace": pace,
			"ended": ended,
			"steady": steady,
		}

	def _months(self) -> list:
		"""All months of the chosen period, also those to come. None when it does not start with a month."""
		b = self.board
		first = b.dates[0]
		if first.day != 1:
			return []
		return [str(add_months(first, n))[:7] for n in range(MONTHS[b.choice.removeprefix("last_")])]

	def _share(self, month) -> float:
		"""How much of a month is over. Yesterday is the last finished day."""
		today = getdate(self.board.today)
		now = str(today)[:7]
		return (month < now) + (month == now) * (today.day - 1) / monthrange(today.year, today.month)[1]

	def sees_all(self, doctype) -> bool:
		if doctype not in self._whole:
			self._whole[doctype] = self._sees_all(doctype)
		return self._whole[doctype]

	def _sees_all(self, doctype) -> bool:
		b = self.board
		filters = b.scope(doctype)
		if frappe.get_meta(doctype).has_field("company"):
			if b.all_companies:
				filters["company"] = ["in", self.companies]
		elif doctype != "Bin" and len(self.every_company) > 1:
			return False  # documents of no company have no target for one
		ask = {
			"fields": [{"COUNT": "name", "as": "v"}],
			"filters": filters,
			"order_by": None,
			"limit": 0,
			"run": False,
		}
		mine, every = frappe.get_list(doctype, **ask), frappe.get_all(doctype, **ask)
		if isinstance(mine, list):  # a virtual doctype
			return False
		if mine.walk() == every.walk():
			return True
		n, of = (b.shared.read(q.walk(), lambda q=q: q.run(as_dict=True))[0].v for q in (mine, every))
		return n == of > 0


def _kept_to(user) -> list:
	"""The companies to which User Permissions keep somebody; none when they may see all."""
	return [p.doc for p in get_user_permissions(user).get("Company", ())]


def query_conditions(user=None, doctype=None) -> str:
	"""The list of targets on the desk. The company is no link, so Frappe does not apply its permissions by itself."""
	kept = _kept_to(user or frappe.session.user)
	names = ", ".join(frappe.db.escape(name) for name in kept)
	return f"`tabCockpit Target`.company in ({names})" if kept else ""


def has_permission(doc, ptype=None, user=None, debug=False) -> bool:
	kept = _kept_to(user or frappe.session.user)
	return not kept or doc.company in kept


def rename_company(doc, method=None, old=None, new=None, merge=False):
	"""The targets go with a company that gets another name. When two become one, those of the other stay."""
	for row in frappe.get_all(
		"Cockpit Target", filters={"company": old}, fields=["name", "figure", "year_start"]
	):
		same = {"figure": row.figure, "company": new, "year_start": row.year_start or ["is", "not set"]}
		if not frappe.db.exists("Cockpit Target", same):
			frappe.db.set_value("Cockpit Target", row.name, "company", new)

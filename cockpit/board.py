"""The figures of a dashboard.

Every figure is a doctype and its filters. It is added up in the database with frappe.get_list from the same
filters that a click opens, so it equals that list as of its time and follows the reader's own permissions. What the
reader may not read or sees masked, or what this site does not have, is left out."""

from functools import wraps
from inspect import signature

import frappe
from frappe import _
from frappe.utils import (
	add_days,
	add_months,
	cint,
	flt,
	fmt_money,
	get_first_day,
	get_last_day,
	getdate,
	nowdate,
)

from cockpit.causes import Cause
from cockpit.period import COMPARE, PERIODS, earlier, span, year_start
from cockpit.shared import Shared
from cockpit.targets import Targets, is_sum

ALL = "__all__"
OWN_FIELDS = frozenset(("name", "owner", "creation", "modified", "modified_by", "docstatus"))
WITH_ABBR = frozenset(("Department", "Warehouse", "Cost Center", "Account"))
SUMS = ("v", "cgst", "sgst", "igst")  # the columns of `Board.lines` that are money
SHARE = 7  # slices of a donut before the rest is "Other"


class NotHere(Exception):
	"""A doctype or field that this site does not have, or that is masked for the reader."""


def optional(fn):
	"""None instead of an error when the site has no such field or the reader may not read it."""

	@wraps(fn)
	def run(self, *args, **kwargs):
		said = len(frappe.local.message_log)
		try:
			return fn(self, *args, **kwargs)
		except NotHere, frappe.PermissionError:
			del frappe.local.message_log[said:]
			return None

	return run


def panel(fn):
	"""Left out when only some figures are asked for."""

	@wraps(fn)
	def run(self, *args, **kwargs):
		return None if self.only is not None else fn(self, *args, **kwargs)

	return run


def between(start, end) -> list:
	return ["between", [str(start), str(end)]]


class Board:
	def __init__(self, company=None, period=None, compare=None, fresh=False, only=None):
		"""`only`: the keys of the figures to make, as of their value and target; nothing else of the dashboard."""
		self.shared = Shared(fresh)
		self.only = only
		self.companies = _companies()
		names = [c.name for c in self.companies]
		if company not in names:
			own = frappe.defaults.get_user_default("Company")
			company = names[0] if ALL in names else own if own in names else (names or [None])[0]
		self.selected = company
		chosen = next((c for c in self.companies if c.name == company), None)
		self.currency = (chosen and chosen.currency) or frappe.db.get_default("currency") or ""
		# one company on the whole site: nothing to choose, so documents without a company count as well
		several = company and frappe.db.count("Company", {"is_group": 0}) > 1
		self.all_companies = company == ALL
		self.company = company if several and company != ALL else None
		self.rates = chosen.rates if chosen and company == ALL else None

		self.today = nowdate()
		first, last = get_first_day(self.today), get_last_day(self.today)
		self.this_month = between(first, last)
		self.last_month = between(add_months(first, -1), add_days(first, -1))
		self.this_year = between(f"{self.today[:4]}-01-01", last)
		self.last_12_months = between(add_months(first, -11), last)

		self.choice = period if period in PERIODS else "year"
		self.compare = compare if compare in COMPARE else "year"
		self.follows = False  # whether anything on this dashboard follows the chosen period
		# the financial year is no secret: who may not read the companies has the same one as the colleagues
		whose = [company] if company and company != ALL else _every_company()
		self.dates = span(self.choice, getdate(self.today), year_start(self.today, whose))
		self.targets = Targets(self)
		self.causes = {}  # {key of a figure: what can say why it moved}
		self.before = earlier(self.choice, self.compare, *self.dates)

	@property
	def period(self) -> list:
		"""The chosen dates, as a filter."""
		self.follows = True
		return between(*self.dates)

	# the database

	def check(self, doctype, fields=(), shown=()):
		"""`fields` must exist. `shown` are those whose values reach the screen: Frappe masks by the name of a column,
		which a sum does not have."""
		if not frappe.db.exists("DocType", doctype):
			raise NotHere(doctype)
		if not frappe.has_permission(doctype, "read"):
			raise frappe.PermissionError
		meta = frappe.get_meta(doctype)
		for field in fields:
			if field not in OWN_FIELDS and not meta.has_field(field):
				raise NotHere(f"{doctype}.{field}")
		if masked := self.masked(doctype).intersection(shown):
			raise NotHere(f"{doctype}: {masked} masked")
		return meta

	def masked(self, doctype, parent=None) -> set:
		"""The fields that this reader sees only in part."""
		find = frappe.get_meta(doctype).get_masked_fields
		# an older Frappe 16 does not take the parent, and then calls a masked field of a line masked for everybody
		of = {"parenttype": parent} if parent and "parenttype" in signature(find).parameters else {}
		return {df.fieldname for df in find(**of)}

	def readable(self, doctype, *fields, parent=None) -> bool:
		"""Whether this site has the fields and the reader may see them in full. `parent`: for the lines of a document."""
		if not frappe.db.exists("DocType", doctype):
			return False
		known = set(frappe.get_meta(doctype).get_permitted_fieldnames(parenttype=parent))
		return not set(fields) - known and not self.masked(doctype, parent).intersection(fields)

	def lines(self, doctype, filters, select, by) -> list:
		"""Sums over the lines of the documents that the reader may see, in one currency. `select` and `by` are SQL of
		`line` and `doc`; the sums must be named in `select` as v or as <tax>."""
		allowed = frappe.get_list(
			doctype, filters=self.scope(doctype, filters), pluck="name", order_by=None, limit=0, run=False
		)
		query = f"""select doc.company, {select}
			from `tab{doctype} Item` line join `tab{doctype}` doc on doc.name = line.parent
			where line.parenttype = {frappe.db.escape(doctype)} and line.parent in (select name from ({allowed}) seen)
			group by doc.company, {by}"""
		hidden = self.masked(doctype) or self.masked(f"{doctype} Item", doctype)
		rows = self.shared.read(query, lambda: frappe.db.sql(query, as_dict=True), share=not hidden)
		if self.rates:
			for row in rows:
				row.update({k: flt(v) * self.rates[row.company] for k, v in row.items() if k in SUMS})
		return rows

	def ask(self, doctype, fields, **how) -> list:
		"""frappe.get_list, or what the same query gave a moment ago."""
		query = frappe.get_list(doctype, fields=fields, run=False, **how)
		if isinstance(query, list):  # a virtual doctype has no query
			return query
		# the same query could give one reader masked values and another the real ones
		return self.shared.read(
			(*query.walk(), fields), lambda: query.run(as_dict=True), share=not self.masked(doctype)
		)

	def scope(self, doctype, filters=None) -> dict:
		"""The filters and the chosen company."""
		filters = dict(filters or {})
		if self.company:
			meta = frappe.get_meta(doctype)
			if meta.has_field("company"):
				filters.setdefault("company", self.company)
			elif doctype == "Bin":
				filters["warehouse"] = ["in", _warehouses(self.company)]
		return filters

	def is_money(self, doctype, field) -> bool:
		df = field and frappe.get_meta(doctype).get_field(field)
		return bool(df and (df.fieldtype == "Currency" or (doctype, field) == ("Bin", "stock_value")))

	def group(self, doctype, filters=None, field=None, by=(), agg="SUM", label=None) -> list:
		"""Rows with v, the count or the sum of a field, for each value of `by`: field names, or "month:<date field>"."""
		dates = [b[6:] for b in by if b.startswith("month:")]
		names = [b for b in by if not b.startswith("month:")]
		shown = [*filter(None, (field, label)), *dates, *names]
		meta = self.check(doctype, [*(filters or {}), *shown], shown)
		convert = self.rates and self.is_money(doctype, field)
		if convert and not meta.has_field("company"):
			raise NotHere(f"{doctype}: money of several currencies and no company to tell them apart")
		if convert:
			self.check(doctype, shown=["company"])
		fields, groups = [*names], [*names]
		for date in dates:
			fields += [{"YEAR": date, "as": "y"}, {"MONTH": date, "as": "m"}]
			groups += ["y", "m"]
		if convert and "company" not in groups:
			fields.append("company")
			groups.append("company")
		fields.append({agg: field, "as": "v"} if field else {"COUNT": "name", "as": "v"})
		if label:
			fields.append({"MAX": label, "as": "label"})
		rows = self.ask(
			doctype,
			fields,
			filters=self.scope(doctype, filters),
			group_by=", ".join(groups) or None,
			order_by=None,
			limit=0,
		)
		out = {}
		for row in rows:
			row.v = flt(row.v) * (self.rates[row.company] if convert and row.company else 1)
			at = (*(row[n] or None for n in names), *((cint(row.y), cint(row.m)) if dates else ()))
			if at in out:
				out[at].v += row.v
			else:
				out[at] = row
		return list(out.values())

	@optional
	def total(self, doctype, filters=None, field=None, agg="SUM"):
		"""A count, or the sum of a field; None when the reader may not know."""
		value = sum(r.v for r in self.group(doctype, filters, field, agg=agg))
		return flt(value, 2) if field else cint(value)

	@optional
	def list(self, doctype, filters=None, fields=("name",), order_by=None, limit=0) -> list:
		self.check(doctype, [*(filters or {}), *fields], fields)
		return self.ask(
			doctype, [*fields], filters=self.scope(doctype, filters), order_by=order_by, limit=limit
		)

	def money(self, value) -> str:
		"""Empty for None, which the reader may not know."""
		if value is None:
			return ""
		text = fmt_money(flt(value), precision=0, currency=self.currency)
		return text if text[:1].isalpha() else text.replace(" ", "")

	def route(self, doctype, filters=None) -> dict:
		return {"doctype": doctype, "filters": self.scope(doctype, filters)}

	# the pieces of a dashboard

	@optional
	def kpi(
		self,
		label,
		icon,
		doctype,
		filters=None,
		field=None,
		agg="SUM",
		color="",
		fmt="",
		note="",
		spark="",
		value=None,
		date="",
		good="",
		compare=True,
		now=False,
		key="",
		why=(),
	):
		"""`spark`: a date field; draws the last six months of the same figure. `value`: a figure made elsewhere.

		`date`: a date field; the figure follows the chosen period and is compared with the earlier dates, and `value`
		may be a function of the dates. `good`: "up" or "down", when a rise is good or bad. `compare=False` where the
		documents change with age: old quotations have had longer to be won. `now`: says that it is as of today.

		`key`: names the figure, which can then have a target. The same key is the same figure on every dashboard; those
		of another app start with the app's name. `why`: the fields by which a compared figure with a key can say what
		moved it, and "item" for the lines of a document."""
		if self.only is not None:
			if key not in self.only:
				return None
			spark, compare = "", False
		rest = filters or {}
		if date:
			filters = {**rest, date: self.period}
		self.check(doctype, filters or (), [field])
		value_of = value if callable(value) else None
		if value_of:
			value = value_of(filters[date])
		elif value is None:
			value = self.total(doctype, filters, field, agg)
			if value is None:
				return None
		out = {
			"label": label,
			"icon": icon,
			"color": color,
			"fmt": fmt or ("money" if self.is_money(doctype, field) else "num"),
			"value": value,
			"note": note,
			"route": self.route(doctype, filters),
		}
		if now:
			out["now"] = True
		if key:
			kind = "now" if not date else "sum" if is_sum(out["fmt"], agg) else "rate"
			out.update(figure=key, good=good, kind=kind)
			out.update(self.targets.about(key, doctype, date, out["fmt"], agg))
		if date and compare:
			then = {**rest, date: between(*self.before)}
			out.update(compared=True, good=good, before=None)
			# without a document there is nothing to compare with, nor after a financial year of over 12 months
			if self.before[1] < self.dates[0] and self.total(doctype, then):
				out["before"] = value_of(then[date]) if value_of else self.total(doctype, then, field, agg)
		if key and why and value_of is None and out.get("before") is not None:
			cause = Cause(self, out, doctype, rest, field, date, agg, why)
			if cause.dimensions:
				self.causes[key] = cause
				out["why"] = cause.named()
		if spark:
			rest = {k: v for k, v in rest.items() if k != spark}
			out["spark"] = self._by_month(doctype, spark, rest, field, 6)
		return out

	def months(self, n=12) -> list[str]:
		first = get_first_day(self.today)
		return [str(add_months(first, i - n + 1))[:7] for i in range(n)]

	def _by_month(self, doctype, date, filters, field, n) -> list:
		months = self.months(n)
		span = between(f"{months[0]}-01", get_last_day(self.today))
		sums = dict.fromkeys(months, 0)
		for row in self.group(doctype, {**(filters or {}), date: span}, field, [f"month:{date}"]):
			sums[f"{cint(row.y)}-{cint(row.m):02d}"] = flt(row.v, 2)
		return list(sums.values())

	@panel
	@optional
	def series(self, name, doctype, date, filters=None, field=None, color="", bars=False, values=None, n=12):
		"""One line, or one set of bars, of a trend. `values`: {"2026-01": 5} made elsewhere."""
		if values is None:
			points = self._by_month(doctype, date, filters, field, n)
		else:
			points = [flt(values.get(m), 2) for m in self.months(n)]
		return {
			"name": name,
			"color": color,
			"bars": bars,
			"values": points,
			"date": date,
			"route": self.route(doctype, filters),
		}

	def trend(self, title, series, fmt="num", n=12):
		series = [s for s in series if s]
		if not series:
			return None
		return {"kind": "trend", "title": title, "fmt": fmt, "months": self.months(n), "series": series}

	def _items(self, doctype, by, filters, field, label=None) -> list:
		"""[{label, value, route}], the largest first."""
		rows = [r for r in self.group(doctype, filters, field, [by], label=label) if flt(r.v, 2)]
		rows.sort(key=lambda r: -r.v)
		names = {} if label else self._names(doctype, by, [r[by] for r in rows[:20] if r[by]])
		return [
			{
				"key": r[by] or "",
				"label": (r.get("label") or names.get(r[by]) or _(str(r[by]))) if r[by] else _("Not set"),
				"value": flt(r.v, 2),
				"route": self.route(doctype, {**(filters or {}), by: r[by] or ["is", "not set"]}),
			}
			for r in rows
		]

	def _names(self, doctype, by, values) -> dict:
		"""What people call the linked records: a customer's name instead of a number, a department without the company."""
		df = frappe.get_meta(doctype).get_field(by)
		if not (df and df.fieldtype == "Link" and values):
			return {}
		title = frappe.get_meta(df.options).title_field
		names = {v: v for v in values}
		if title and title not in self.masked(df.options):
			found = frappe.get_all(
				df.options, filters={"name": ["in", values]}, fields=["name", title], as_list=True
			)
			names.update({name: text for name, text in found if text})
		if df.options in WITH_ABBR and not self.rates:
			ends = [f" - {abbr}" for abbr in frappe.get_all("Company", pluck="abbr") if abbr]
			for name, text in names.items():
				names[name] = next((text.removesuffix(e) for e in ends if text.endswith(e)), text)
		return names

	@panel
	@optional
	def donut(self, title, doctype, by, filters=None, field=None, center="", colors=None, label=None):
		items = self._items(doctype, by, filters, field, label)
		for item in items:
			item["color"] = (colors or {}).get(item["key"], "")
		if len(items) > SHARE + 1:
			rest = flt(sum(i["value"] for i in items[SHARE:]), 2)
			items = [*items[:SHARE], {"label": _("Other"), "value": rest, "color": "var(--gray-500)"}]
		return self._donut(title, items, center, doctype, field)

	@panel
	@optional
	def slices(self, title, doctype, parts, field=None, center=""):
		"""A donut of [(label, filters, colour)]."""
		items = [
			{
				"label": label,
				"color": color,
				"value": self.total(doctype, filters, field),
				"route": self.route(doctype, filters),
			}
			for label, filters, color in parts
		]
		return self._donut(title, [i for i in items if i["value"]], center, doctype, field)

	def _donut(self, title, items, center, doctype, field):
		fmt = "money" if self.is_money(doctype, field) else "num"
		return {"kind": "donut", "title": title, "center": center or _("total"), "fmt": fmt, "items": items}

	@panel
	@optional
	def bars(self, title, doctype, by, filters=None, field=None, top=8, label=None, fmt=""):
		items = self._items(doctype, by, filters, field, label)
		return self.ranking(
			title,
			items[:top],
			fmt or ("money" if self.is_money(doctype, field) else "num"),
			count=len(items),
			total=flt(sum(i["value"] for i in items), 2),
		)

	def ranking(self, title, items, fmt="num", count=None, total=0, empty=""):
		return {
			"kind": "bars",
			"title": title,
			"fmt": fmt,
			"items": items,
			"count": count or len(items),
			"total": total,
			"empty": empty,
		}

	def by_branch(self, title, doctype, filters=None, field=None):
		"""Only where the documents have a branch, as with an accounting dimension."""
		panel = self.bars(title, doctype, "branch", filters, field)
		return panel if panel and any(i["key"] for i in panel["items"]) else None

	@panel
	@optional
	def rows(self, title, doctype, filters, fields, make, order_by, top=6, empty=""):
		"""The first documents of a list. `make(row)` returns line1, line2, value or text, pill."""
		meta = frappe.get_meta(doctype)
		convert = self.rates and meta.has_field("company")
		names = {"name", *fields, *(["company"] if convert else [])}
		found = self.list(doctype, filters, sorted(names), order_by, top)
		if found is None:
			return None
		items = []
		for row in found:
			item = make(row)
			if convert and item.get("value"):
				item["value"] = flt(item["value"]) * self.rates.get(row.company, 1)
			items.append({**item, "route": {"form": [doctype, row.name]}})
		return {
			"kind": "rows",
			"title": title,
			"items": items,
			"count": self.total(doctype, filters),
			"route": self.route(doctype, filters),
			"empty": empty,
		}

	def table(self, title, columns, items, fmt="num"):
		return (
			{"kind": "table", "title": title, "columns": columns, "items": items, "fmt": fmt}
			if items
			else None
		)


def day(value) -> str:
	return frappe.format(value, "Date") if value else ""


def days_late(due, today) -> str:
	late = (getdate(today) - getdate(due)).days if due else 0
	return "" if late <= 0 else _("1 day late") if late == 1 else _("{0} days late").format(late)


def _every_company() -> list:
	if not frappe.db.exists("DocType", "Company"):
		return []
	return frappe.get_all("Company", filters={"is_group": 0}, pluck="name")


def _warehouses(company) -> list:
	return frappe.get_all("Warehouse", filters={"company": company}, pluck="name") or [""]


def _companies() -> list:
	"""The companies of the reader. All of them together come first, if their money can be added up."""
	if not frappe.db.exists("DocType", "Company") or not frappe.has_permission("Company", "read"):
		return []
	found = frappe.get_list(
		"Company",
		filters={"is_group": 0},
		fields=["name", "abbr", "default_currency as currency"],
		order_by="name",
		limit=0,
	)
	if len(found) < 2:
		return found
	group = frappe.get_all("Company", filters={"is_group": 1}, pluck="default_currency", limit=1)
	currency = (group and group[0]) or frappe.db.get_default("currency") or found[0].currency
	rates = {c.name: _rate(c.currency, currency) for c in found}
	if all(rates.values()):
		mixed = rates if any(c.currency != currency for c in found) else None
		found.insert(0, frappe._dict(name=ALL, abbr=_("All companies"), currency=currency, rates=mixed))
	return found


def _rate(from_currency, to_currency) -> float:
	"""Today's rate, 0 if there is none. Kept for six hours, a missing one for one hour."""
	if from_currency == to_currency:
		return 1.0
	key = f"cockpit_rate:{from_currency}:{to_currency}:{nowdate()}"
	rate = frappe.cache.get_value(key)
	if rate is None:
		from erpnext.setup.utils import get_exchange_rate

		said = len(frappe.local.message_log)
		try:
			rate = flt(get_exchange_rate(from_currency, to_currency, nowdate()))
		except Exception:
			rate = 0.0
		del frappe.local.message_log[said:]
		frappe.cache.set_value(key, rate, expires_in_sec=6 * 3600 if rate else 3600)
	return rate

"""What a reader wants to be told about a figure, and the morning check that tells it.

An alert belongs to one reader. It is worked out as that reader, through the same tiles, so a message never says more
than the dashboard would. What was told is remembered, so that a figure that stays wrong is told once."""

import json
from copy import deepcopy
from html import escape, unescape
from random import shuffle
from urllib.parse import quote

import frappe
from frappe import _
from frappe.desk.desktop import Workspace
from frappe.desk.doctype.notification_settings.notification_settings import (
	is_email_notifications_enabled,
	is_notifications_enabled,
)
from frappe.utils import add_days, cint, date_diff, flt, formatdate, get_first_day, get_url, getdate, nowdate
from frappe.utils.data import slug, strip_html

from cockpit.board import ALL, Board
from cockpit.registry import for_reader, placement

OFF = 0.1  # so far from the pace is worth a message
EARLY = 8  # the day from which a month says something
CLOSING = 3  # the day on which the month before is complete: two days for late entries
REST = 7  # days between two messages about the same


# the alerts of a reader


def find(figure, company):
	"""The alert of the session's user, never of another."""
	name = frappe.db.get_value(
		"Cockpit Alert", {"user": frappe.session.user, "figure": figure, "company": company or ""}
	)
	return frappe.get_doc("Cockpit Alert", name) if name else None


def of_reader(company) -> set:
	return set(
		frappe.get_all(
			"Cockpit Alert", filters={"user": frappe.session.user, "company": company or ""}, pluck="figure"
		)
	)


def company_name(company) -> str:
	return _("All companies") if company == ALL else company or ""


def silent_for(user) -> dict:
	"""Why nothing would arrive."""
	from frappe.utils.scheduler import is_scheduler_inactive

	return {
		"no_check": is_scheduler_inactive(verbose=False),
		"no_bell": not is_notifications_enabled(user),
		"no_mail": not (_has_account() and is_email_notifications_enabled(user)),
	}


def query_conditions(user=None, doctype=None) -> str:
	user = user or frappe.session.user
	return "" if _sees_others(user) else f"`tabCockpit Alert`.user = {frappe.db.escape(user)}"


def has_permission(doc, ptype=None, user=None, debug=False) -> bool:
	user = user or frappe.session.user
	return doc.user == user or _sees_others(user)


def _sees_others(user) -> bool:
	return user == "Administrator" or "System Manager" in frappe.get_roles(user)


def rename_company(doc, method=None, old=None, new=None, merge=False):
	for row in frappe.get_all("Cockpit Alert", filters={"company": old}, fields=["name", "user", "figure"]):
		if not frappe.db.exists("Cockpit Alert", {"user": row.user, "figure": row.figure, "company": new}):
			frappe.db.set_value("Cockpit Alert", row.name, "company", new)


def forget_reader(doc, method=None):
	frappe.db.delete("Cockpit Alert", {"user": doc.name})


# when to tell


def met(alert, tile, currency, day, ended) -> dict:
	"""{condition: whether it holds}, without those that cannot be judged now. `ended`: the tile is of the last month."""
	value, kind, goal = flt(tile["value"]), tile["kind"], tile.get("target")
	adds_up = kind == "sum"
	settled = ended or kind == "now" or day >= EARLY
	out = {}
	if alert.off_target and goal:
		least, amount = goal["least"], goal["amount"]
		if not adds_up:
			if settled:
				out["target"] = value < amount if least else value > amount
		else:
			if not least:
				out["limit"] = value > amount
			pace = amount if ended else goal["pace"]
			# the limit says it all when it is passed, and when the month is over
			if settled and pace and not out.get("limit") and (least or not ended):
				out["pace"] = (
					value <= flt(pace * (1 - OFF), 2) if least else value >= flt(pace * (1 + OFF), 2)
				)
	if alert.direction and (tile["fmt"] != "money" or alert.currency == currency):
		above = alert.direction == "Above"
		# a sum is small at the start of a month: whether it stayed below is known at the end
		if (above or ended) if adds_up else settled:
			out["own"] = value > flt(alert.amount) if above else value < flt(alert.amount)
	return out


def news(state, holds, today, month="", ended=False) -> list:
	"""The conditions to tell now. `state` remembers them: {condition: {on: last told, met: told and still so}}."""
	out = []
	for name, holding in holds.items():
		key = f"{name} {month}".strip()
		before = state.get(key)
		if before and ended:
			continue
		if not holding:
			if before:
				before["met"] = False
		elif not before or (not before["met"] and date_diff(today, before["on"]) >= REST):
			state[key] = {"on": str(today), "met": True}
			out.append(name)
	return out


# the morning check


def check():
	"""Gives each reader a job of its own."""
	users = frappe.get_all("Cockpit Alert", pluck="user", distinct=True, order_by=None)
	shuffle(users)  # when the queue is full, not always the same ones have to wait for the next morning
	for user in users:
		try:
			frappe.enqueue(
				"cockpit.alerts.check_reader",
				queue="long",
				job_id=f"cockpit_alerts:{user}",
				deduplicate=True,
				user=user,
			)
		except Exception:
			frappe.log_error("Cockpit Alert: a reader could not be checked")
			return


def check_reader(user):
	if not frappe.db.get_value("User", user, "enabled") or not is_notifications_enabled(user):
		return
	before = frappe.session.user, frappe.local.lang
	frappe.set_user(user)
	frappe.local.lang = frappe.translate.get_user_lang(user)
	try:
		_tell(user, _messages(user))
	finally:
		frappe.set_user(before[0])
		frappe.local.lang = before[1]


def _messages(user) -> list:
	"""[(alert, text, link)], and the alerts remember what they told."""
	today = getdate(nowdate())
	first = getdate(get_first_day(today))
	this, last = str(first)[:7], str(add_days(first, -1))[:7]
	rows = frappe.get_all("Cockpit Alert", filters={"user": user}, fields=["*"], order_by="creation", limit=0)
	entries, places = for_reader(), _places()
	out, groups = [], {}
	for row in rows:
		row.state = json.loads(row.told or "{}")
		groups.setdefault(row.company or "", []).append(row)
	for company, alerts in groups.items():
		ending = []
		for period, ended, month in (("month", False, this), ("last_month", True, last)):
			for alert, board, tile, key in _tiles(
				company, ending if ended else alerts, period, entries, places
			):
				# what could not be put into words was not told
				state = deepcopy(alert.state)
				try:
					holds = met(alert, tile, board.currency, today.day, ended)
					# a figure over a period starts afresh with each month
					found = news(state, holds, today, "" if tile["kind"] == "now" else month, ended)
					link = _link(places, key, alert, month)
					out += [(alert, _text(name, alert, tile, board, ended), link) for name in found]
				except Exception:
					frappe.log_error(f"Cockpit Alert {alert.name}")
					continue
				alert.state = state
				if ended:
					alert.state["closed"] = last
				elif (
					tile["kind"] == "sum"
					and today.day >= CLOSING
					and alert.state.get("closed") != last
					and getdate(alert.since) < first
				):
					ending.append(alert)
	for row in rows:
		# the months that nobody asks about any more
		state = {k: v for k, v in row.state.items() if " " not in k or k.split()[1] in (this, last)}
		if (told := json.dumps(state)) != row.told:
			frappe.db.set_value("Cockpit Alert", row.name, "told", told, update_modified=False)
	return out


def _tiles(company, alerts, period, entries, places):
	"""(alert, board, tile, dashboard) for every alert whose figure this reader sees."""
	waiting = {a.figure: a for a in alerts}
	own = {a.dashboard for a in alerts}
	for key in sorted(entries, key=lambda k: (k not in places, k not in own)):
		if not waiting:
			return
		try:
			board = Board(company or None, period, only=set(waiting))
			if (board.selected or "") != company:
				return  # no longer a company of this reader
			tiles = frappe.get_attr(entries[key]["make"])(board).get("kpis", [])
		except Exception:
			frappe.log_error(f"Cockpit Alert: {key}")
			continue
		for tile in tiles:
			if tile and tile.get("figure") in waiting:
				alert = waiting.pop(tile["figure"])
				if tile["value"] is not None:
					yield alert, board, tile, key


def _places() -> dict:
	"""{dashboard: the workspace that shows it to this reader}"""
	out = {}
	for workspace, key in placement().items():
		if key not in out and _opens(workspace):
			out[key] = workspace
	return out


def _opens(workspace) -> bool:
	"""Whether the reader may open it: it has roles of its own, and modules can be blocked."""
	try:
		return bool(Workspace({"name": workspace, "title": workspace, "public": 1}).is_permitted())
	except Exception:
		return False


def _link(places, key, alert, month) -> str:
	"""It names the month: read later, `this month` would be another one."""
	if key not in places:
		return f"/desk/cockpit-alert/{alert.name}"
	what = ":".join((key, alert.figure, month, alert.company or ""))
	return f"/desk/{quote(slug(places[key]))}?cockpit={quote(what, safe='')}"


def _text(name, alert, tile, board, ended) -> str:
	value, goal = flt(tile["value"]), tile.get("target") or {}
	amount = flt(alert.amount) if name == "own" else goal["amount"]
	least = goal.get("least")
	pace = amount if ended else goal.get("pace")
	off = int(flt(abs(value - pace) / pace * 100, 2)) if name == "pace" else 0
	above = alert.direction == "Above"
	if name == "pace":
		if ended:
			text = _("{figure} ended {month} {off}% below its target: {value} of {amount}.")
		elif least:
			text = _("{figure} is {off}% behind this month: {value}, by now it should be {pace}.")
		else:
			text = _("{figure} is {off}% above its pace this month: {value}, by now it should be {pace}.")
	elif name == "limit":
		if ended:
			text = _("{figure} passed its limit in {month}: {value}, the limit was {amount}.")
		else:
			text = _("{figure} has passed its limit for this month: {value}, the limit is {amount}.")
	elif name == "target":
		if least:
			text = _("{figure} is below its target: {value}, the target is {amount}.")
		else:
			text = _("{figure} is over its limit: {value}, the limit is {amount}.")
	elif tile["kind"] != "sum":
		text = (
			_("{figure} is above {amount}: {value}.") if above else _("{figure} is below {amount}: {value}.")
		)
	elif not ended:
		text = _("{figure} has passed {amount} this month: {value}.")
	elif above:
		text = _("{figure} passed {amount} in {month}: {value}.")
	else:
		text = _("{figure} stayed below {amount} in {month}: {value}.")
	said = {
		"month": formatdate(board.dates[0], "MMMM yyyy"),
		"off": off,
		"value": _said(board, value, tile["fmt"]),
		"amount": _said(board, amount, tile["fmt"]),
		"pace": _said(board, pace, tile["fmt"]),
	}
	said = {k: escape(str(v)) for k, v in said.items()}
	company = company_name(alert.company)
	return text.format(figure=f"<b>{escape(tile['label'])}</b>", **said) + (
		f" {escape(company)}" if company else ""
	)


def _said(board, value, fmt) -> str:
	if value is None:
		return ""
	if fmt == "money":
		return board.money(value)
	number = f"{flt(value, 1):,.1f}".removesuffix(".0")
	if fmt == "pct":
		return f"{number}%"
	return {"hours": _("{0} h"), "days": _("{0} d")}.get(fmt, "{0}").format(number)


# how it arrives


def _tell(user, messages):
	for alert, text, link in messages:
		frappe.new_doc(
			"Notification Log",
			subject=text,
			type="Alert",  # Frappe sends no mail of its own for these
			for_user=user,
			from_user=user,
			document_type="Cockpit Alert",
			document_name=alert.name,
			link=link,
		).insert(ignore_permissions=True)
	by_mail = [(text, link) for alert, text, link in messages if cint(alert.email)]
	if not by_mail or not is_email_notifications_enabled(user):
		return
	frappe.db.savepoint("cockpit_mail")
	try:
		if _has_account():
			_mail(user, by_mail)
	except Exception:
		# what the bell says stays told
		frappe.db.rollback(save_point="cockpit_mail")
		frappe.log_error("Cockpit Alert: e-mail")


def _mail(user, messages):
	one = unescape(strip_html(messages[0][0]))
	show = _("Show")
	frappe.sendmail(
		recipients=[frappe.db.get_value("User", user, "email")],
		subject=one if len(messages) == 1 else _("{0} alerts from your dashboards").format(len(messages)),
		message="".join(
			f'<p>{text}<br><a href="{escape(get_url(link))}">{escape(show)}</a></p>'
			for text, link in messages
		),
		header=[_("Alerts"), "orange"],
		add_unsubscribe_link=0,
	)


def _has_account() -> bool:
	from frappe.email.doctype.email_account.email_account import EmailAccount

	return bool(EmailAccount.find_default_outgoing())

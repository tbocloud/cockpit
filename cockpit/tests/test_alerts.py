import json
from unittest.mock import patch

import frappe
from frappe.utils import add_days, flt, getdate

from cockpit import alerts, api, setup
from cockpit.board import ALL, Board
from cockpit.targets import ROLE
from cockpit.tests.test_cockpit import ACCOUNTS, NOBODY, CockpitCase, make_user

BOSS = "cockpit-boss@example.com"
# no documents of the site are so far ahead
AUGUST = "2041-08-{:02d}".format
SEPTEMBER = "2041-09-{:02d}".format
WHERE = {"key": "finance", "figure": "revenue"}


def tile(value, kind="sum", fmt="num", **goal):
	out = {"value": value, "kind": kind, "fmt": fmt}
	return {**out, "target": {"least": True, "pace": None, "amount": 100, **goal}} if goal else out


def watch(**more):
	return frappe._dict(off_target=0, direction="", amount=0, currency="", **more)


class TestWhen(CockpitCase):
	"""Each kind of figure on both sides of its limit."""

	def holds(self, tile, day=15, ended=False, **more):
		return alerts.met(frappe._dict({**watch(), **more}), tile, "INR", day, ended)

	def test_off_the_pace(self):
		for value, pace in ((45.01, False), (45, True)):
			self.assertEqual(self.holds(tile(value, pace=50), off_target=1), {"pace": pace})
		self.assertEqual(self.holds(tile(0, pace=20), 7, off_target=1), {})
		self.assertEqual(self.holds(tile(0, pace=20), 8, off_target=1), {"pace": True})

	def test_above_the_pace_and_over_the_limit(self):
		for value, holds in (
			(54.99, {"limit": False, "pace": False}),
			(55, {"limit": False, "pace": True}),
			(100, {"limit": False, "pace": True}),
			(100.01, {"limit": True}),
		):
			self.assertEqual(self.holds(tile(value, pace=50, least=False), off_target=1), holds)
		# the limit of the month counts from its first day
		self.assertEqual(self.holds(tile(101, pace=None, least=False), 1, off_target=1), {"limit": True})
		self.assertEqual(self.holds(tile(99, pace=None, least=False), 1, off_target=1), {"limit": False})

	def test_the_month_that_ended(self):
		end = {"day": 3, "ended": True}
		for value, short in ((90, True), (90.01, False)):
			self.assertEqual(self.holds(tile(value, ended=True), **end, off_target=1), {"pace": short})
		self.assertEqual(self.holds(tile(120, ended=True, least=False), **end, off_target=1), {"limit": True})
		for value, below in ((49, True), (50, False)):
			self.assertEqual(self.holds(tile(value), **end, direction="Below", amount=50), {"own": below})
		self.assertEqual(self.holds(tile(1), 20, direction="Below", amount=50), {})

	def test_own_amount(self):
		for kind in ("sum", "now"):
			for value, above in ((50, False), (51, True)):
				self.assertEqual(
					self.holds(tile(value, kind), 1, direction="Above", amount=50), {"own": above}
				)
		self.assertEqual(self.holds(tile(49, "now"), 1, direction="Below", amount=50), {"own": True})

	def test_rates_and_balances_against_their_target(self):
		self.assertEqual(self.holds(tile(99, "rate", "pct", steady=True), 7, off_target=1), {})
		for value, low in ((99, True), (100, False)):
			self.assertEqual(
				self.holds(tile(value, "rate", "pct", steady=True), 8, off_target=1), {"target": low}
			)
		for value, high in ((100, False), (101, True)):
			self.assertEqual(
				self.holds(tile(value, "now", steady=True, least=False), 1, off_target=1), {"target": high}
			)

	def test_an_amount_in_another_currency(self):
		ask = {"direction": "Above", "amount": 1}
		self.assertEqual(self.holds(tile(5, fmt="money"), **ask, currency="USD"), {})
		self.assertEqual(self.holds(tile(5, fmt="money"), **ask, currency="INR"), {"own": True})

	def test_told_once(self):
		state = {}

		def on(day, holds, month="2041-08", **more):
			return alerts.news(state, {"own": holds}, getdate(day), month, **more)

		told = [on(AUGUST(day), True) for day in range(10, 21)]
		self.assertEqual(told, [["own"], *[[]] * 10])
		# it swings: again after a week, also when it was already so before the week was over
		self.assertEqual(on(AUGUST(21), False), [])
		self.assertEqual(on(AUGUST(22), True), ["own"])
		self.assertEqual(on(AUGUST(23), False), [])
		self.assertEqual([on(AUGUST(day), True) for day in (24, 28, 29)], [[], [], ["own"]])
		self.assertEqual(on(SEPTEMBER(1), True, "2041-09"), ["own"])
		self.assertEqual(on(SEPTEMBER(3), True, ended=True), [])
		self.assertEqual(alerts.news({}, {"own": True}, getdate(SEPTEMBER(3)), "2041-08", True), ["own"])


class TestCheck(CockpitCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup.sync()
		make_user(BOSS, "Accounts Manager", ROLE)

	def setUp(self):
		super().setUp()
		self.on(AUGUST(11))  # ten of the 31 days are over
		for where in ("board", "targets"):
			self.enterContext(patch(f"cockpit.{where}.year_start", return_value=getdate("2041-04-01")))
		for doctype in ("Cockpit Target", "Cockpit Alert", "Notification Log", "Email Queue"):
			frappe.db.delete(doctype)

	def on(self, day):
		for where in ("board", "alerts", "api"):
			self.enterContext(patch(f"cockpit.{where}.nowdate", return_value=day))

	def sell(self, amount, day="2041-08-05", **more):
		return self.raw("Sales Invoice", docstatus=1, posting_date=day, base_net_total=amount, **more)

	def goal(self, amount=310, figure="revenue", steady=False, **more):
		months = {f"month_{n}": amount for n in range(1, 13)}
		values = {"figure": figure, "label": figure, "company": self.company, "direction": "At least"}
		values.update({"amount": amount} if steady else {"year_start": "2041-04-01", **months})
		frappe.new_doc("Cockpit Target", **{**values, **more}).insert(ignore_permissions=True)

	def ask(self, user=BOSS, **more):
		frappe.set_user(user)
		api.set_alert(**{**WHERE, "company": self.company, **more})
		frappe.set_user("Administrator")

	def check(self, user=BOSS, day=None) -> list:
		if day:
			self.on(day)
		old = set(frappe.get_all("Notification Log", pluck="name"))
		alerts.check_reader(user)
		self.assertEqual(frappe.session.user, "Administrator")
		return [
			r
			for r in frappe.get_all(
				"Notification Log",
				fields=["name", "subject", "link", "for_user", "type"],
				order_by="creation",
			)
			if r.name not in old
		]

	def test_behind_the_target(self):
		self.goal()
		self.sell(82)
		self.ask(off_target=True)
		(said,) = self.check()
		self.assertIn("<b>Revenue</b> is 18% behind this month", said.subject)
		for amount in ("82", "100", self.company):
			self.assertIn(amount, said.subject)
		self.assertEqual((said.for_user, said.type), (BOSS, "Alert"))
		self.assertIn("?cockpit=finance%3Arevenue%3A2041-08%3A", said.link)
		for day in range(12, 22):
			self.assertEqual(self.check(day=AUGUST(day)), [])

	def test_the_amount_is_the_one_on_the_tile(self):
		self.sell(50, customer="_a")
		self.sell(70, customer="_b")
		for user in (BOSS, ACCOUNTS):
			self.ask(user, direction="Above", amount=10)
		frappe.get_doc(
			{"doctype": "User Permission", "user": ACCOUNTS, "allow": "Customer", "for_value": "_a"}
		).insert(ignore_permissions=True, ignore_links=True)
		self.addCleanup(frappe.cache.hdel, "user_permissions", ACCOUNTS)
		for user, amount in ((BOSS, 120), (ACCOUNTS, 50)):
			frappe.set_user(user)
			board = Board(self.company, "month")
			shown = api.get("finance", self.company, "month")["kpis"]
			self.assertEqual(next(k["value"] for k in shown if k["figure"] == "revenue"), amount)
			frappe.set_user("Administrator")
			(said,) = self.check(user)
			self.assertIn(f": {board.money(amount)}.", said.subject)

	def test_who_may_no_longer_see_it_hears_nothing(self):
		self.sell(50)
		self.ask(ACCOUNTS, direction="Above", amount=10)
		frappe.get_doc("User", ACCOUNTS).remove_roles("Accounts User")
		self.assertEqual(self.check(ACCOUNTS), [])
		self.assertTrue(frappe.db.exists("Cockpit Alert", {"user": ACCOUNTS}))
		frappe.get_doc("User", ACCOUNTS).add_roles("Accounts User")
		self.assertEqual(len(self.check(ACCOUNTS)), 1)

	def test_a_masked_amount(self):
		self.sell(50)
		self.ask(direction="Above", amount=10)
		with patch.object(Board, "masked", lambda s, d, p=None: {"base_net_total"}):
			self.assertEqual(self.check(), [])
		self.assertEqual(len(self.check()), 1)

	def test_an_app_that_is_gone(self):
		self.sell(50)
		self.ask(direction="Above", amount=10)
		frappe.new_doc(
			"Cockpit Alert", user=BOSS, figure="gone", label="Gone", company=self.company, direction="Above"
		).update({"dashboard": "gone_app", "since": AUGUST(1)}).insert(ignore_permissions=True)
		self.assertEqual(len(self.check()), 1)
		with patch("cockpit.alerts.for_reader", return_value={}):
			self.assertEqual(self.check(day=AUGUST(30)), [])
		frappe.set_user(BOSS)
		api.remove_alert("gone", self.company)
		self.assertFalse(frappe.db.exists("Cockpit Alert", {"figure": "gone"}))

	def test_who_wants_no_notifications(self):
		self.sell(50)
		self.ask(direction="Above", amount=10)
		with patch("cockpit.alerts.is_notifications_enabled", return_value=False):
			self.assertEqual(self.check(), [])
		frappe.db.set_value("User", BOSS, "enabled", 0)
		self.assertEqual(self.check(), [])
		frappe.db.set_value("User", BOSS, "enabled", 1)
		self.assertEqual(len(self.check()), 1)

	def test_the_last_day_and_a_check_that_was_missed(self):
		self.ask(direction="Above", amount=10)
		self.assertEqual(self.check(day=AUGUST(31)), [])
		self.sell(50, AUGUST(31))
		for day in (1, 2):
			self.assertEqual(self.check(day=SEPTEMBER(day)), [])
		(said,) = self.check(day=SEPTEMBER(5))  # not on the 3rd
		self.assertIn("in August 2041", said.subject)
		self.assertIn("%3A2041-08%3A", said.link)
		self.assertEqual(self.check(day=SEPTEMBER(6)), [])

	def test_a_month_below_an_amount(self):
		self.sell(5)
		self.ask(direction="Below", amount=10)
		self.assertEqual(self.check(day=AUGUST(31)), [])
		(said,) = self.check(day=SEPTEMBER(3))
		self.assertIn("stayed below", said.subject)
		# this alert was not there when the month ended
		self.on(SEPTEMBER(4))
		self.ask(direction="Below", amount=20)
		self.assertEqual(self.check(day=SEPTEMBER(5)), [])
		self.assertEqual(len(self.check(day="2041-10-03")), 1)

	def test_what_was_told_is_not_told_again_at_the_end(self):
		self.sell(50)
		self.ask(direction="Above", amount=10)
		self.assertEqual(len(self.check()), 1)
		self.assertEqual(self.check(day=SEPTEMBER(3)), [])

	def test_saving_again_starts_afresh(self):
		self.sell(50)
		self.ask(direction="Above", amount=10)
		self.assertEqual(len(self.check()), 1)
		self.ask(direction="Above", amount=20)
		self.assertEqual(frappe.db.count("Cockpit Alert"), 1)
		self.assertEqual(len(self.check()), 1)

	def test_three_entries_and_one_mail(self):
		self.sell(50, outstanding_amount=40, due_date=AUGUST(6))
		for figure in ("revenue", "receivables", "overdue_receivables"):
			self.ask(figure=figure, direction="Above", amount=10, email=True)
		with (
			patch("cockpit.alerts._has_account", return_value=True),
			patch("frappe.sendmail") as mail,
		):
			self.assertEqual(len(self.check()), 3)
			mail.assert_called_once()
			sent = mail.call_args.kwargs
			self.assertEqual(sent["recipients"], [BOSS])
			self.assertEqual(sent["message"].count("<a href="), 3)
			self.assertEqual(self.check(day=AUGUST(12)), [])
			mail.assert_called_once()

	def test_a_mail_that_fails(self):
		self.sell(50)
		self.ask(direction="Above", amount=10, email=True)
		with (
			patch("cockpit.alerts._has_account", return_value=True),
			patch("frappe.sendmail", side_effect=frappe.OutgoingEmailError),
			patch("frappe.log_error") as log,
		):
			self.assertEqual(len(self.check()), 1)
			log.assert_called_once()
			self.assertEqual(self.check(day=AUGUST(12)), [])

	def test_a_dashboard_that_fails(self):
		self.sell(50)
		self.ask(direction="Above", amount=10)
		with (
			patch("cockpit.dashboards.erpnext.finance", side_effect=ZeroDivisionError),
			patch("frappe.log_error") as log,
		):
			self.assertEqual(len(self.check()), 1)  # another dashboard has the figure as well
			self.assertTrue(log.called)

	def test_a_rate_starts_afresh_each_month(self):
		def quote(day, status):
			self.raw("Quotation", docstatus=1, status=status, transaction_date=day, base_grand_total=1)

		frappe.get_doc("User", BOSS).add_roles("Sales Manager")  # reads quotations
		self.goal(60, "quote_win_rate", steady=True)
		for month in ("08", "09"):
			quote(f"2041-{month}-02", "Ordered")
			quote(f"2041-{month}-03", "Lost")
		self.ask(key="sales", figure="quote_win_rate", off_target=True)
		(said,) = self.check()
		self.assertIn("is below its target: 50%, the target is 60%", said.subject)
		self.assertEqual([self.check(day=SEPTEMBER(day)) for day in (1, 7)], [[], []])
		self.assertEqual(len(self.check(day=SEPTEMBER(8))), 1)
		self.assertEqual(self.check(day=SEPTEMBER(20)), [])

	def test_what_could_not_be_said_is_said_later(self):
		self.sell(50)
		self.ask(direction="Above", amount=10)
		with patch("cockpit.alerts._text", side_effect=KeyError), patch("frappe.log_error") as log:
			self.assertEqual(self.check(), [])
			log.assert_called_once()
		self.assertEqual(len(self.check(day=AUGUST(12))), 1)

	def test_in_the_language_of_the_reader(self):
		self.sell(50)
		self.ask(direction="Above", amount=10)
		frappe.db.set_value("User", BOSS, "language", "de")
		frappe.clear_document_cache("User", BOSS)
		self.addCleanup(frappe.clear_document_cache, "User", BOSS)
		seen, before = [], frappe.local.lang
		text = alerts._text

		def spy(*args):
			seen.append(frappe.local.lang)
			return text(*args)

		with patch("cockpit.alerts._text", spy):
			self.check()
		self.assertEqual((seen, frappe.local.lang), (["de"], before))

	def test_a_workspace_that_the_reader_may_not_open(self):
		self.sell(50)
		self.ask(direction="Above", amount=10)
		with patch("cockpit.alerts._opens", return_value=False):
			(said,) = self.check()
		self.assertTrue(said.link.startswith("/desk/cockpit-alert/"))
		self.assertTrue(alerts._opens("Home") or alerts._opens("Selling"))

	def test_each_reader_is_a_job(self):
		for user in (BOSS, ACCOUNTS):
			self.ask(user, direction="Above", amount=10)
		self.ask(figure="spend", direction="Above", amount=10)
		with patch("frappe.enqueue") as enqueue:
			alerts.check()
		self.assertEqual({c.kwargs["user"] for c in enqueue.call_args_list}, {BOSS, ACCOUNTS})
		self.assertEqual(enqueue.call_count, 2)

	def test_the_form(self):
		frappe.set_user(BOSS)
		where = {**WHERE, "company": self.company}
		form = api.alert(**where)
		self.assertEqual((form["exists"], form["target"], form["kind"]), (False, None, "sum"))
		self.assertRaises(frappe.ValidationError, lambda: api.set_alert(**where))
		self.assertRaises(
			frappe.ValidationError, lambda: api.set_alert(**where, direction="Above", amount=float("nan"))
		)
		api.set_alert(**where, direction="Below", amount=-5, email=True)
		form = api.alert(**where)
		self.assertEqual(
			(form["exists"], form["direction"], form["amount"], form["email"]), (True, "Below", -5, True)
		)
		bells = {k["figure"]: k["alert"] for k in api.get("finance", self.company)["kpis"]}
		self.assertTrue(bells.pop("revenue"))
		self.assertFalse(any(bells.values()))
		api.remove_alert("revenue", self.company)
		self.assertFalse(api.alert(**where)["exists"])

	def test_the_alerts_of_another(self):
		self.ask(direction="Above", amount=10)
		name = frappe.db.get_value("Cockpit Alert", {"user": BOSS})
		frappe.set_user(ACCOUNTS)
		self.assertFalse(api.alert(**WHERE, company=self.company)["exists"])
		api.remove_alert("revenue", self.company)
		self.assertTrue(frappe.db.exists("Cockpit Alert", name))
		self.assertEqual(frappe.get_list("Cockpit Alert"), [])
		for right in ("read", "delete", "write"):
			self.assertFalse(frappe.has_permission("Cockpit Alert", right, doc=name))
		frappe.set_user(BOSS)
		self.assertEqual(frappe.get_list("Cockpit Alert", pluck="name"), [name])
		for right, allowed in (("read", True), ("delete", True), ("write", False), ("create", False)):
			self.assertEqual(frappe.has_permission("Cockpit Alert", right, doc=name), allowed, right)
		frappe.set_user("Administrator")
		frappe.get_doc("User", NOBODY).add_roles("System Manager")
		frappe.set_user(NOBODY)
		for right, allowed in (("read", True), ("delete", True), ("write", False)):
			self.assertEqual(frappe.has_permission("Cockpit Alert", right, doc=name), allowed, right)

	def test_who_does_not_see_the_figure_sets_nothing(self):
		frappe.set_user(NOBODY)
		for run in (
			lambda: api.alert(**WHERE, company=self.company),
			lambda: api.set_alert(**WHERE, company=self.company, direction="Above", amount=1),
		):
			self.assertRaises(frappe.PermissionError, run)

	def test_a_renamed_company_and_a_deleted_user(self):
		self.ask(direction="Above", amount=10)
		alerts.rename_company(None, None, self.company, "Another")
		self.assertEqual(frappe.db.get_value("Cockpit Alert", {"user": BOSS}, "company"), "Another")
		alerts.forget_reader(frappe._dict(name=BOSS))
		self.assertFalse(frappe.db.count("Cockpit Alert"))

	def test_names_are_not_markup(self):
		self.sell(50)
		self.ask(direction="Above", amount=10)
		with patch("cockpit.alerts.company_name", return_value="<i>A & B</i>"):
			(said,) = self.check()
		self.assertIn("&lt;i&gt;A &amp; B&lt;/i&gt;", said.subject)

	def test_only_some_figures(self):
		self.sell(50, outstanding_amount=40, due_date=AUGUST(6))
		whole = {k["figure"]: k for k in api.get("finance", self.company, "month")["kpis"]}
		from cockpit.dashboards.erpnext import finance

		made = finance(Board(self.company, "month", only={"revenue", "overdue_receivables"}))
		some = [k for k in made["kpis"] if k]
		self.assertEqual([k["figure"] for k in some], ["revenue", "overdue_receivables"])
		for k in some:
			self.assertEqual(flt(k["value"]), flt(whole[k["figure"]]["value"]))
			self.assertNotIn("spark", k)
		self.assertFalse(made["trend"] or made["donut"] or any(made["panels"]))

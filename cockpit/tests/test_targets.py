import json
from unittest.mock import patch

import frappe
from frappe.utils import add_days, flt, getdate

from cockpit import api, registry, setup
from cockpit.board import ALL, Board
from cockpit.targets import ROLE, Targets, rename_company
from cockpit.tests.test_cockpit import ACCOUNTS, CockpitCase, make_user

BOSS = "cockpit-boss@example.com"
TODAY = "2026-08-11"  # ten of the 31 days of August are over
WHERE = {"key": "finance", "figure": "revenue"}


class TestTargets(CockpitCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup.sync()
		make_user(BOSS, "Accounts Manager", ROLE)

	def setUp(self):
		super().setUp()
		for name, value in (("nowdate", TODAY), ("year_start", getdate("2026-04-01"))):
			self.enterContext(patch(f"cockpit.board.{name}", return_value=value))
		self.enterContext(patch("cockpit.targets.year_start", return_value=getdate("2026-04-01")))
		frappe.db.delete("Cockpit Target")

	def goal(self, figure="revenue", months=None, **more):
		values = {"figure": figure, "label": figure, "company": self.company, "direction": "At least", **more}
		if months:
			values.update({"year_start": "2026-04-01", **{f"month_{n + 1}": v for n, v in enumerate(months)}})
		return frappe.new_doc("Cockpit Target", **values).insert(ignore_permissions=True)

	def tile(self, period="year", figure="revenue", company=None):
		made = api.get("finance", company or self.company, period)
		return next(k for k in made["kpis"] if k.get("figure") == figure)

	def test_a_period_is_the_sum_of_its_months(self):
		self.goal(months=[100, 100, 100, 200, 310, 300, 0, 0, 0, 0, 0, 90])
		year = self.tile()["target"]
		self.assertEqual((year["amount"], year["pace"], year["ended"]), (1200, 600, False))
		quarter = self.tile("quarter")["target"]
		self.assertEqual((quarter["amount"], quarter["pace"]), (810, 300))
		month = self.tile("month")["target"]
		self.assertEqual((month["amount"], month["pace"]), (310, 100))
		ended = self.tile("last_quarter")["target"]
		self.assertEqual((ended["amount"], ended["pace"], ended["ended"]), (300, None, True))
		# months of another year have no target
		self.assertNotIn("target", self.tile("last_year"))

	def test_no_pace_before_the_first_day_is_over(self):
		self.goal(months=[10] * 12)
		with patch("cockpit.board.nowdate", return_value="2026-08-01"):
			self.assertIsNone(self.tile("month")["target"]["pace"])
			self.assertEqual(self.tile()["target"]["pace"], 40)

	def test_one_amount_holds_for_every_period(self):
		self.goal("receivables", amount=8, direction="At most")
		for period in ("month", "last_year"):
			target = self.tile(period, "receivables")["target"]
			self.assertEqual((target["amount"], target["least"], target["pace"]), (8, False, None))

	def test_all_companies_need_a_target_each(self):
		b = Board(self.company)
		b.all_companies, b.selected, b.rates = True, ALL, {"A": 2, "B": 1}
		b.companies = [frappe._dict(name=n) for n in (ALL, "A", "B")]
		self.goal(months=[10] * 12, company="A")
		self.assertIsNone(Targets(b).target("revenue", False, True))
		second = self.goal(months=[1] * 12, company="B")
		self.assertEqual(Targets(b).target("revenue", False, True)["amount"], 252)
		self.assertEqual(Targets(b).target("revenue", False, False)["amount"], 132)
		second.db_set("direction", "At most")
		self.assertIsNone(Targets(b).target("revenue", False, True))

	def test_a_rate_is_not_added_up_over_companies(self):
		self.goal("rate", amount=40)
		b = Board(self.company)
		self.assertIn("target", b.targets.about("rate", "Quotation", "transaction_date", "pct", "SUM"))
		b = Board(self.company)
		b.all_companies, b.selected, b.companies = True, ALL, [frappe._dict(name=self.company)]
		self.assertIn("target", b.targets.about("rate", "Quotation", "", "num", "SUM"))
		for fmt, agg in (("pct", "SUM"), ("num", "AVG")):
			self.assertFalse(b.targets.about("rate", "Quotation", "", fmt, agg))

	def test_the_list_on_the_desk_keeps_to_the_companies(self):
		mine = self.goal(months=[10] * 12)
		other = self.goal(months=[10] * 12, company="Other")
		frappe.get_doc("User", BOSS).add_roles("System Manager")
		frappe.get_doc(
			{"doctype": "User Permission", "user": BOSS, "allow": "Company", "for_value": self.company}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.cache.hdel, "user_permissions", BOSS)
		frappe.set_user(BOSS)
		self.assertEqual(frappe.get_list("Cockpit Target", pluck="name"), [mine.name])
		self.assertTrue(frappe.has_permission("Cockpit Target", "delete", doc=mine.name))
		self.assertFalse(frappe.has_permission("Cockpit Target", "delete", doc=other.name))

	def test_who_sees_a_part_sees_no_target(self):
		self.goal(months=[10] * 12)
		for customer in ("_a", "_b"):
			self.raw("Sales Invoice", docstatus=1, posting_date=TODAY, customer=customer, base_net_total=5)
		frappe.set_user(BOSS)
		self.assertEqual(self.tile()["target"]["amount"], 120)
		self.assertTrue(self.tile()["can_target"])
		frappe.set_user("Administrator")
		frappe.get_doc(
			{"doctype": "User Permission", "user": BOSS, "allow": "Customer", "for_value": "_a"}
		).insert(ignore_permissions=True, ignore_links=True)
		self.addCleanup(frappe.cache.hdel, "user_permissions", BOSS)
		frappe.set_user(BOSS)
		tile = self.tile()
		self.assertNotIn("target", tile)
		self.assertNotIn("can_target", tile)
		for ask in (api.target, api.remove_target):
			self.assertRaises(frappe.PermissionError, ask, **WHERE, company=self.company)

	def test_who_is_kept_to_a_company_sees_all_of_it(self):
		self.goal(months=[10] * 12)
		self.raw("Sales Invoice", docstatus=1, posting_date=TODAY, customer="_a", base_net_total=5)
		frappe.get_doc(
			{"doctype": "User Permission", "user": BOSS, "allow": "Company", "for_value": self.company}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.cache.hdel, "user_permissions", BOSS)
		frappe.set_user(BOSS)
		self.assertIn("target", self.tile())

	def test_set_change_and_remove(self):
		frappe.set_user(BOSS)
		where = {**WHERE, "company": self.company}
		form = api.target(**where)
		self.assertEqual((form["exists"], form["direction"], len(form["months"])), (False, "At least", 12))
		self.assertEqual(form["months"][0]["month"], "2026-04")
		api.set_target(**where, direction="At most", months=json.dumps([5] * 12))  # as the form sends it
		self.assertEqual(self.tile()["target"]["amount"], 60)
		self.assertTrue(self.tile()["target"]["least"])  # a rise of revenue is good, whatever is sent
		api.set_target(**where, direction="At least", months=[6] * 12)
		self.assertEqual(frappe.db.count("Cockpit Target"), 1)
		# Frappe writes no history while tests run
		self.assertTrue(frappe.get_meta("Cockpit Target").track_changes)
		self.assertEqual(api.target(**where)["amount"], 72)
		api.remove_target(**where)
		self.assertNotIn("target", self.tile())

	def test_who_may_not_set_one(self):
		where = {**WHERE, "company": self.company}
		self.goal(months=[10] * 12)
		frappe.set_user(ACCOUNTS)
		tile = self.tile()
		self.assertIn("target", tile)
		self.assertNotIn("can_target", tile)
		for run in (
			lambda: api.target(**where),
			lambda: api.set_target(**where, direction="At least", months=[1] * 12),
			lambda: api.remove_target(**where),
		):
			self.assertRaises(frappe.PermissionError, run)
		self.assertFalse(frappe.has_permission("Cockpit Target", "read"))
		frappe.set_user(BOSS)
		for wrong in ({"company": "No Such"}, {"figure": "no_such"}, {"key": "no_such"}):
			self.assertRaises(frappe.PermissionError, lambda wrong=wrong: api.target(**{**where, **wrong}))

	def test_amounts_that_make_no_sense(self):
		where = {**WHERE, "company": self.company, "direction": "At least"}
		for months in ([0] * 12, [-1, *[5] * 11], [float("nan")] * 12, [5] * 11, None):
			self.assertRaises(
				frappe.ValidationError, lambda months=months: api.set_target(**where, months=months)
			)

	def test_a_company_with_another_name_keeps_its_targets(self):
		self.goal(months=[10] * 12)
		rename_company(None, None, self.company, "Another")
		self.assertEqual(frappe.db.get_value("Cockpit Target", {"figure": "revenue"}, "company"), "Another")

	def test_a_key_is_the_same_figure_everywhere(self):
		seen = {}
		for key in registry.for_reader():
			for k in api.get(key)["kpis"]:
				if k.get("figure"):
					same = (k["route"], flt(k["value"], 2), k["fmt"], k["good"])
					self.assertEqual(seen.setdefault(k["figure"], same), same, f"{key}: {k['figure']}")
		self.assertIn("revenue", seen)

	def test_a_year_that_starts_within_a_month(self):
		self.goal(months=[10] * 12)
		with (
			patch("cockpit.board.year_start", return_value=getdate("2026-04-15")),
			patch("cockpit.targets.year_start", return_value=getdate("2026-04-15")),
		):
			tile = self.tile()
			self.assertNotIn("target", tile)
			self.assertNotIn("can_target", tile)

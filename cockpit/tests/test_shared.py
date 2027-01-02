from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from cockpit import api
from cockpit.board import Board
from cockpit.shared import Shared
from cockpit.tests.test_cockpit import ACCOUNTS, HR, CockpitCase, make_user

OTHER = "cockpit-ac2@example.com"
SALE = {"docstatus": 1, "base_net_total": 31, "customer": "_c", "customer_name": "C"}


class SharedCase(CockpitCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(OTHER, "Accounts User")

	def setUp(self):
		super().setUp()
		self.forget()
		# what these tests have added up is of no use to the site
		self.addCleanup(self.forget)

	def forget(self):
		frappe.cache.delete_keys("cockpit_rows")
		frappe.cache.delete_keys("masked_fields")

	def sell(self, **more):
		self.raw("Sales Invoice", **{**SALE, "posting_date": nowdate(), **more})
		frappe.db.transaction_writes = 0  # as if another request had saved it

	def sales(self, user=None, **more):
		if user:
			frappe.set_user(user)
		return Board(**more).total("Sales Invoice", {"docstatus": 1}, "base_net_total")

	def asked(self, run) -> list:
		"""The queries on documents of sales while `run` runs."""
		seen, sql = [], frappe.db.sql

		def watch(query, *args, **kwargs):
			if "tabSales Invoice" in str(query):
				seen.append(str(query))
			return sql(query, *args, **kwargs)

		with patch.object(frappe.db, "sql", watch):
			run()
		return seen

	def mask(self, doctype, field):
		df = frappe.get_meta(doctype).get_field(field)
		before = df.get("mask")
		df.mask = 1
		self.addCleanup(df.set, "mask", before)
		frappe.cache.delete_keys("masked_fields")


class TestShared(SharedCase):
	def test_rows_come_back_as_they_were(self):
		frappe.db.transaction_writes = 0
		row = frappe._dict(a=Decimal("1.5"), b=date(2027, 1, 2), c=timedelta(hours=3), d=None)
		first = Shared().read("x", lambda: [row])
		first[0].a = 0
		frappe.local.cache.clear()
		self.assertEqual(Shared().read("x", self.fail), [row])

	def test_nothing_is_a_result_too(self):
		frappe.db.transaction_writes = 0
		self.assertEqual(Shared().read("x", list), [])
		self.assertEqual(Shared().read("x", self.fail), [])

	def test_afresh_and_its_age(self):
		frappe.db.transaction_writes = 0
		with patch("cockpit.shared.time", return_value=1000):
			Shared().read("x", lambda: [{"v": 1}])
		with patch("cockpit.shared.time", return_value=1020):
			old, new = Shared(), Shared(fresh=True)
			self.assertEqual(old.read("x", self.fail), [{"v": 1}])
			self.assertEqual(new.read("x", lambda: [{"v": 2}]), [{"v": 2}])
			self.assertEqual((old.age, new.age), (20, 0))
			self.assertEqual(Shared().read("x", self.fail), [{"v": 2}])

	def test_what_is_not_saved_yet_is_not_shared(self):
		frappe.db.transaction_writes = 1
		self.assertEqual(Shared().read("x", lambda: [{"v": 1}]), [{"v": 1}])
		frappe.db.transaction_writes = 0
		self.assertEqual(Shared().read("x", lambda: [{"v": 2}]), [{"v": 2}])

	def test_without_the_cache(self):
		frappe.db.transaction_writes = 0
		with (
			patch.object(frappe.cache, "get_value", side_effect=TimeoutError) as get,
			patch.object(frappe.cache, "set_value", side_effect=TimeoutError) as put,
		):
			shared = Shared()
			for v in (1, 2):
				self.assertEqual(shared.read("x", lambda v=v: [{"v": v}]), [{"v": v}])
		self.assertEqual((get.call_count, put.call_count), (1, 0))

	def test_an_error_of_the_database_is_not_hidden(self):
		frappe.db.transaction_writes = 0
		with self.assertRaises(ZeroDivisionError):
			Shared().read("x", lambda: 1 / 0)


class TestReaders(SharedCase):
	def test_the_same_permissions_share(self):
		self.sell()
		first = self.sales(ACCOUNTS)
		again = []
		self.assertFalse(self.asked(lambda: again.append(self.sales(OTHER))))
		self.assertEqual(again, [first])

	def test_different_permissions_do_not(self):
		self.sell()
		self.sell(customer="_d", base_net_total=7)
		everything = self.sales(ACCOUNTS)
		frappe.set_user("Administrator")
		frappe.get_doc(
			{"doctype": "User Permission", "user": OTHER, "allow": "Customer", "for_value": "_d"}
		).insert(ignore_permissions=True, ignore_links=True)
		frappe.db.transaction_writes = 0
		self.addCleanup(frappe.cache.hdel, "user_permissions", OTHER)
		self.assertEqual(self.sales(OTHER), 7)
		self.assertEqual(self.sales(ACCOUNTS), everything)

	def test_a_whole_dashboard_for_the_second_reader(self):
		self.sell()
		frappe.set_user(ACCOUNTS)
		first = api.get("finance")
		frappe.set_user(OTHER)
		second = {}
		self.assertFalse(self.asked(lambda: second.update(api.get("finance"))))
		self.assertEqual(second["kpis"], first["kpis"])
		self.assertTrue(self.asked(lambda: api.get("finance", fresh=True)))

	def test_refresh_now_sees_what_is_new(self):
		self.sell()
		first = self.sales()
		self.sell()
		self.assertEqual(self.sales(), first)
		self.assertEqual(self.sales(fresh=True), first + 31)
		self.assertEqual(self.sales(), first + 31)


class TestMasked(SharedCase):
	def test_a_masked_amount_is_left_out_everywhere(self):
		self.sell(due_date=add_days(nowdate(), -100), outstanding_amount=33)
		self.mask("Sales Invoice", "base_net_total")
		self.mask("Sales Invoice", "outstanding_amount")
		self.assertIsNotNone(self.sales())  # Administrator sees everything
		frappe.set_user(ACCOUNTS)
		b = Board()
		sold = ("Sales Invoice", {"docstatus": 1})
		self.assertIsNone(b.total(*sold, "base_net_total"))
		self.assertIsNone(b.kpi("x", "cash", *sold, "base_net_total"))
		self.assertIsNone(b.kpi("x", "cash", *sold, "base_net_total", value=5))
		self.assertIsNone(b.bars("x", "Sales Invoice", "customer", field="base_net_total"))
		self.assertIsNone(b.series("x", "Sales Invoice", "posting_date", field="base_net_total"))
		self.assertIsNone(b.rows("x", *sold, ["outstanding_amount"], dict, "name"))
		self.assertTrue(b.total(*sold))  # how many is no secret
		labels = {k["label"] for k in api.get("finance")["kpis"]}
		self.assertNotIn("Revenue", labels)
		self.assertNotIn("Receivables", labels)
		self.assertIn("Spend", labels)

	def test_a_masked_dimension_or_label_is_not_offered(self):
		self.sell()
		self.mask("Sales Invoice", "customer_name")
		frappe.set_user(ACCOUNTS)
		b = Board()
		self.assertIsNone(b.bars("x", "Sales Invoice", "customer_name"))
		self.assertIsNone(b.bars("x", "Sales Invoice", "customer", label="customer_name"))
		self.assertTrue(b.bars("x", "Sales Invoice", "customer"))

	def test_who_sees_something_masked_shares_nothing(self):
		self.sell()
		self.mask("Sales Invoice", "customer_name")
		self.assertTrue(self.asked(lambda: self.sales(ACCOUNTS)))
		self.assertTrue(self.asked(lambda: self.sales(OTHER)))

	def test_half_a_cash_flow_is_not_shown(self):
		self.mask("Payment Entry", "base_paid_amount")
		frappe.set_user(ACCOUNTS)
		labels = {k["label"] for k in api.get("cash")["kpis"]}
		self.assertNotIn("Paid out", labels)
		self.assertNotIn("Net cash flow", labels)
		self.assertIn("Received today", labels)

	def test_gst_of_masked_lines(self):
		from cockpit.dashboards.tax import _tax

		if not frappe.get_meta("Sales Invoice Item").has_field("cgst_amount"):
			self.skipTest("India Compliance is not installed")
		frappe.set_user(ACCOUNTS)
		self.assertIsNotNone(_tax(Board(), "Sales Invoice", {"docstatus": 1}))
		self.mask("Sales Invoice Item", "cgst_amount")
		self.assertIsNone(_tax(Board(), "Sales Invoice", {"docstatus": 1}))

	def test_an_older_frappe_does_not_take_the_parent(self):
		b = Board()
		with patch("frappe.model.meta.Meta.get_masked_fields", lambda self: []):
			self.assertEqual(b.masked("Sales Invoice Item", parent="Sales Invoice"), set())

	def test_payroll_of_a_masked_month(self):
		if not frappe.db.exists("DocType", "Salary Slip"):
			self.skipTest("HRMS is not installed")
		self.mask("Salary Slip", "start_date")
		frappe.set_user(HR)
		labels = {k["label"] for k in api.get("payroll")["kpis"]}
		self.assertFalse({"Net pay", "Gross pay", "Deductions", "Salary slips"} & labels)
		self.assertIn("Slips not submitted", labels)

	def test_money_of_a_masked_company_is_not_converted(self):
		self.mask("Sales Invoice", "company")
		frappe.set_user(ACCOUNTS)
		b = Board()
		b.company, b.rates = None, {self.company: 2}
		self.assertIsNone(b.total("Sales Invoice", {"docstatus": 1}, "base_net_total"))

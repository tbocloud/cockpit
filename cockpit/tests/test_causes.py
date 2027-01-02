from unittest.mock import patch

import frappe
from frappe.utils import flt, getdate

from cockpit import api, registry
from cockpit.board import Board
from cockpit.tests.test_cockpit import ACCOUNTS, HR, CockpitCase

NOW, THEN = "2026-08-05", "2025-08-05"


class TestCauses(CockpitCase):
	def setUp(self):
		super().setUp()
		for name, value in (("nowdate", "2026-08-11"), ("year_start", getdate("2026-04-01"))):
			self.enterContext(patch(f"cockpit.board.{name}", return_value=value))

	def sell(self, doctype, date, customer, items, tax=0, **more):
		net = sum(items.values())
		day = "transaction_date" if doctype == "Sales Order" else "posting_date"
		values = {"base_net_total": net, "base_total_taxes_and_charges": tax, "base_grand_total": net + tax}
		name = self.raw(doctype, docstatus=1, customer=customer, **{day: date}, **values, **more)
		for item, amount in items.items():
			self.raw(
				f"{doctype} Item",
				parent=name,
				parenttype=doctype,
				parentfield="items",
				item_code=item,
				item_name=f"Name {item}",
				base_net_amount=amount,
			)
		return name

	def ask(self, figure="revenue", by=None, key="finance", **more):
		return api.why(key, figure, by, self.company, **{"period": "month", **more})

	def parts(self, found):
		return {m["label"]: m["value"] for m in found["up"] + found["down"]}

	def adds_up(self, found):
		named = sum(self.parts(found).values())
		self.assertAlmostEqual(named + found["taxes"] + found["others"], found["change"], 2)

	def test_customers_and_items(self):
		self.sell("Sales Invoice", THEN, "_gone", {"_i1": 40})
		self.sell("Sales Invoice", THEN, "_a", {"_i1": 100})
		self.sell("Sales Invoice", NOW, "_a", {"_i1": 130, "_i2": 20})
		self.sell("Sales Invoice", NOW, "_same", {"_i2": 5})
		self.sell("Sales Invoice", THEN, "_same", {"_i2": 5})
		found = self.ask()
		self.assertEqual((found["by"], found["change"]), ("customer", 10))
		self.assertEqual(self.parts(found), {"_a": 50, "_gone": -40})
		self.adds_up(found)
		found = self.ask(by="item")
		self.assertEqual(self.parts(found), {"Name _i2": 20, "Name _i1": -10})
		self.assertEqual(found["others"], 0)

	def test_five_each_way_and_the_others(self):
		self.sell("Sales Invoice", THEN, "_x", {"_i": 1})
		for n in range(7):
			self.sell("Sales Invoice", NOW, f"_up{n}", {"_i": 10 + n})
			self.sell("Sales Invoice", THEN, f"_down{n}", {"_i": 20 + n})
		found = self.ask()
		self.assertEqual([m["value"] for m in found["up"]], [16, 15, 14, 13, 12])
		self.assertEqual([m["value"] for m in found["down"]], [-26, -25, -24, -23, -22])
		self.assertEqual(found["others"], 11 + 10 - 21 - 20 - 1)
		self.adds_up(found)

	def test_a_total_with_tax_has_a_row_for_it(self):
		self.sell("Sales Order", THEN, "_a", {"_i1": 100}, tax=5)
		self.sell("Sales Order", NOW, "_a", {"_i1": 180}, tax=9)
		found = self.ask("orders", "item", "sales")
		self.assertEqual((found["change"], found["taxes"], found["others"]), (84, 4, 0))
		self.assertEqual(self.ask("orders", "customer", "sales")["taxes"], 0)

	def test_a_member_opens_what_it_counts(self):
		self.sell("Sales Invoice", THEN, "_gone", {"_i1": 40})
		self.sell("Sales Invoice", NOW, "_a", {"_i1": 130, "_i2": 20})
		self.sell("Sales Invoice", NOW, None, {None: 7})
		for by, old in (("customer", "_gone"), ("item", None)):
			found = self.ask(by=by)
			for m in found["up"] + found["down"]:
				filters = {
					tuple(k.split(".")) if "." in k else k: v for k, v in m["route"]["filters"].items()
				}
				filters = [
					[
						*(k if isinstance(k, tuple) else ("Sales Invoice", k)),
						*(v if isinstance(v, list) else ("=", v)),
					]
					for k, v in filters.items()
				]
				rows = frappe.get_list("Sales Invoice", filters=filters, pluck="posting_date", distinct=True)
				self.assertTrue(rows, m)
				self.assertEqual({str(r) for r in rows}, {THEN if m["label"] == old else NOW})

	def test_every_list_adds_up_to_its_tile(self):
		asked = set()
		for date, n in ((THEN, 3), (NOW, 5)):
			for doctype in ("Sales Invoice", "Sales Order"):
				for i in range(n):
					self.sell(doctype, date, f"_c{i}", {f"_i{i}": 10.335 * (i + n), "_j": 3.333}, tax=1.117)
			pay = {"docstatus": 1, "posting_date": date, "party": "_p", "party_name": "P"}
			self.raw("Payment Entry", payment_type="Receive", base_received_amount=7 * n, **pay)
			self.raw("Payment Entry", payment_type="Pay", base_paid_amount=3 * n, **pay)
			for _i in range(n):
				self.raw("Lead", lead_name="_l", status="Open", creation=f"{date} 10:00:00")
		for period in ("month", "year", "last_month"):
			for key in registry.for_reader():
				for k in api.get(key, self.company, period)["kpis"]:
					for d in k.get("why", ()):
						found = self.ask(k["figure"], d["by"], key, period=period)
						self.assertEqual(found["change"], flt(k["value"] - k["before"], 2))
						self.adds_up(found)
						if d["by"] != "item":
							known = self.parts(found)
							self.assertTrue(
								len(known) >= 5 or abs(found["others"]) < 0.05, (key, k["figure"], d, found)
							)
						asked.add((k["figure"], d["by"]))
		self.assertTrue(
			{("revenue", "item"), ("orders", "item"), ("paid_out", "party"), ("new_leads", "lead_owner")}
			<= asked
		)

	def test_two_currencies(self):
		second = self.second_company("USD")
		for company, customer in ((self.company, "_a"), (second, "_b")):
			self.sell("Sales Invoice", THEN, customer, {"_i": 10}, company=company)
			self.sell("Sales Invoice", NOW, customer, {"_i": 30}, company=company)
		b = Board(self.company, "month")
		b.company, b.rates = None, {c: 1 for c in frappe.get_all("Company", pluck="name")} | {second: 80}
		tile = b.kpi(
			"x",
			"",
			"Sales Invoice",
			{"docstatus": 1},
			"base_net_total",
			date="posting_date",
			key="x",
			why=("customer", "item"),
		)
		for by, parts in (("customer", {"_b": 1600, "_a": 20}), ("item", {"Name _i": 1620})):
			found = b.causes["x"].why(by)
			self.assertEqual(self.parts(found), parts)
			self.assertEqual(found["change"], tile["value"] - tile["before"])
			self.assertEqual(found["others"], 0)

	def test_a_new_invoice_is_never_left_to_the_others(self):
		self.addCleanup(frappe.cache.delete_keys, "cockpit_rows")
		frappe.cache.delete_keys("cockpit_rows")
		self.sell("Sales Invoice", THEN, "_a", {"_i": 10})
		self.sell("Sales Invoice", NOW, "_a", {"_i": 30})
		frappe.db.transaction_writes = 0  # as if another request had saved them
		self.assertEqual(self.ask()["change"], 20)
		self.sell("Sales Invoice", NOW, "_b", {"_i": 500})
		frappe.db.transaction_writes = 0
		for by, parts in (("customer", {"_b": 500, "_a": 20}), ("item", {"Name _i": 520})):
			found = self.ask(by=by)
			self.assertEqual((found["change"], self.parts(found), found["others"]), (520, parts, 0))
		# and the tile follows from the cache
		tiles = api.get("finance", self.company, "month")["kpis"]
		tile = next(k for k in tiles if k.get("figure") == "revenue")
		self.assertEqual(tile["value"] - tile["before"], 520)

	def test_nothing_to_compare_has_no_causes(self):
		frappe.db.delete("Sales Invoice", {"posting_date": ["between", ["2025-08-01", "2025-08-11"]]})
		self.sell("Sales Invoice", NOW, "_a", {"_i": 10})
		tile = next(
			k for k in api.get("finance", self.company, "month")["kpis"] if k.get("figure") == "revenue"
		)
		self.assertNotIn("why", tile)
		self.assertRaises(frappe.PermissionError, self.ask)

	def test_what_the_reader_may_not_know(self):
		self.sell("Sales Invoice", THEN, "_a", {"_i": 10})
		self.sell("Sales Invoice", NOW, "_a", {"_i": 30})
		frappe.set_user(HR)
		self.assertRaises(frappe.PermissionError, self.ask)
		frappe.set_user(ACCOUNTS)
		self.assertEqual({d["by"] for d in self.ask()["dimensions"]} - {"branch"}, {"customer", "item"})
		self.assertRaises(frappe.PermissionError, self.ask, "net_cash_flow", None, "cash")
		self.assertRaises(frappe.PermissionError, api.why, "finance", "revenue", None, "No Such", "month")
		for doctype, field, gone in (
			("Sales Invoice Item", "item_name", "item"),
			("Sales Invoice", "customer", "customer"),
		):
			df = frappe.get_meta(doctype).get_field(field)
			before = df.get("mask")
			df.mask = 1
			self.addCleanup(df.set, "mask", before)
			self.addCleanup(frappe.cache.delete_keys, "masked_fields")
			frappe.cache.delete_keys("masked_fields")
			# a dimension that is not offered is not given when asked for either
			if gone == "item":
				found = self.ask(by="item")
				self.assertEqual(found["by"], "customer")
				self.assertNotIn("item", {d["by"] for d in found["dimensions"]})
		tile = next(
			k for k in api.get("finance", self.company, "month")["kpis"] if k.get("figure") == "revenue"
		)
		self.assertFalse({"item", "customer"} & {d["by"] for d in tile.get("why", ())})

	def test_a_reader_kept_to_a_customer(self):
		for date, amount in ((THEN, 10), (NOW, 30)):
			self.sell("Sales Invoice", date, "_mine", {"_i": amount})
			self.sell("Sales Invoice", date, "_other", {"_i2": amount * 2})
		frappe.get_doc(
			{"doctype": "User Permission", "user": ACCOUNTS, "allow": "Customer", "for_value": "_mine"}
		).insert(ignore_permissions=True, ignore_links=True)
		self.addCleanup(frappe.cache.hdel, "user_permissions", ACCOUNTS)
		frappe.set_user(ACCOUNTS)
		self.assertEqual(self.parts(self.ask()), {"_mine": 20})
		self.assertEqual(self.parts(self.ask(by="item")), {"Name _i": 20})

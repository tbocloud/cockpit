import json

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_months, flt, get_first_day, nowdate

from cockpit import api, desk, registry, setup
from cockpit.board import ALL, Board, between
from cockpit.period import PERIODS

HR, ACCOUNTS, NOBODY = "cockpit-hr@example.com", "cockpit-ac@example.com", "cockpit-no@example.com"


def make_user(email, *roles):
	if not frappe.db.exists("User", email):
		frappe.new_doc("User", email=email, first_name=email, send_welcome_email=0).insert(
			ignore_permissions=True
		)
	frappe.get_doc("User", email).add_roles(*roles)


class CockpitCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.addClassCleanup(frappe.db.rollback)
		make_user(HR, "HR Manager")
		make_user(ACCOUNTS, "Accounts User")
		make_user(NOBODY, "Website Manager")
		cls.company = frappe.get_all("Company", filters={"is_group": 0}, pluck="name", order_by="name")[0]

	def setUp(self):
		frappe.db.savepoint("cockpit")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="cockpit")

	def raw(self, doctype, **values):
		"""A row without the document's own checks: only the counting is tested here."""
		if not frappe.db.exists("DocType", doctype):
			return None  # a site without that app
		doc = frappe.get_doc({"doctype": doctype, "company": self.company, **values})
		doc.name = frappe.generate_hash(length=12)
		doc.db_insert()
		return doc.name

	def second_company(self, currency):
		name = f"_Cockpit {currency}"
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": name,
				"abbr": f"_C{currency}",
				"default_currency": currency,
				"is_group": 0,
			}
		).update({"name": name, "lft": 0, "rgt": 0}).db_insert()
		return name


class TestFigures(CockpitCase):
	def fill(self):
		today, before = nowdate(), add_days(nowdate(), -40)
		bill = {
			"docstatus": 1,
			"base_net_total": 31,
			"base_total_taxes_and_charges": 5,
			"posting_date": today,
		}
		late = {"outstanding_amount": 33, "due_date": before}
		self.raw("Sales Invoice", customer="_c", customer_name="C", **bill, **late)
		self.raw("Sales Invoice", customer="_c", posting_date=today, docstatus=0)
		self.raw("Purchase Invoice", supplier="_s", supplier_name="S", **bill, **late)
		pay = {
			"docstatus": 1,
			"posting_date": today,
			"party": "_p",
			"party_name": "P",
			"mode_of_payment": "Cash",
		}
		self.raw("Payment Entry", payment_type="Receive", base_received_amount=70, **pay)
		self.raw("Payment Entry", payment_type="Pay", base_paid_amount=55, **pay)
		self.raw("Quotation", docstatus=1, status="Open", transaction_date=today, base_grand_total=9)
		self.raw("Sales Order", docstatus=1, transaction_date=today, base_grand_total=11, status="To Bill")
		self.raw("Purchase Order", docstatus=1, transaction_date=today, base_grand_total=12, status="To Bill")
		self.raw("Material Request", docstatus=1, status="Pending")
		self.raw("Lead", lead_name="_l", status="Quotation", utm_source=None)
		self.raw("Opportunity", status="Open", base_opportunity_amount=100)
		self.raw(
			"Asset",
			docstatus=1,
			status="Submitted",
			net_purchase_amount=500,
			purchase_date=today,
			asset_name="A",
		)
		self.raw("Project", project_name="_p", status="Open", percent_complete=30, expected_end_date=before)
		self.raw("Task", subject="_t", status="Working", exp_end_date=before)
		self.raw("Timesheet", start_date=today, total_hours=7.5)
		self.raw("Issue", subject="_i", status="Open", priority="High", opening_date=today)
		self.raw(
			"Work Order", docstatus=1, status="In Process", qty=5, produced_qty=2, planned_start_date=today
		)
		self.raw("Quality Inspection", docstatus=1, status="Rejected", report_date=today)
		self.raw("Bin", item_code="_i", warehouse="_w", stock_value=40, actual_qty=4, projected_qty=-1)
		one = self.raw(
			"Employee", employee_name="_E", status="Active", date_of_joining=add_months(today, -24)
		)
		self.raw("Employee", employee_name="_L", status="Left", relieving_date=today)
		self.raw(
			"Attendance", employee=one, status="Present", attendance_date=today, docstatus=1, late_entry=1
		)
		self.raw(
			"Employee Checkin", employee=one, employee_name="_E", time=f"{today} 09:00:00", log_type="IN"
		)
		leave = {"employee": one, "employee_name": "_E", "leave_type": "_t", "total_leave_days": 1}
		self.raw("Leave Application", docstatus=1, status="Approved", from_date=today, to_date=today, **leave)
		self.raw("Leave Application", docstatus=0, status="Open", from_date=today, to_date=today, **leave)
		slip = {"start_date": today, "base_net_pay": 900, "base_gross_pay": 1000, "base_total_deduction": 100}
		self.raw("Salary Slip", docstatus=1, employee=one, employee_name="_E", **slip)
		claim = {"employee": one, "employee_name": "_E", "posting_date": today}
		self.raw("Expense Claim", approval_status="Draft", docstatus=0, base_total_claimed_amount=21, **claim)
		self.raw(
			"Expense Claim",
			approval_status="Approved",
			status="Unpaid",
			docstatus=1,
			base_total_sanctioned_amount=22,
			**claim,
		)
		self.raw("Job Applicant", status="Open", job_title="_j")
		self.raw("Interview", status="Pending", scheduled_on=add_days(today, 1), job_applicant="_a")
		self.raw("Goal", status="In Progress", progress=40, end_date=before, employee=one, employee_name="_E")
		self.raw("Appraisal", docstatus=1, end_date=today, final_score=4)

	def fill_school(self):
		today, before = nowdate(), add_days(nowdate(), -3)
		one = self.raw("Student", student_name="_S", enabled=1)
		self.raw("Student Applicant", application_status="Applied", application_date=today)
		self.raw("Program Enrollment", docstatus=1, student=one, enrollment_date=today, program="_p")
		self.raw("Student Group", student_group_name="_g", disabled=0)
		self.raw(
			"Course Schedule", schedule_date=today, student_group="_g", course="_c", from_time="10:00:00"
		)
		mark = {"docstatus": 1, "student": one, "student_name": "_S", "student_group": "_g"}
		self.raw("Student Attendance", status="Absent", date=today, **mark)
		self.raw("Student Attendance", status="Present", date=before, **mark)
		self.raw("Assessment Plan", docstatus=1, assessment_name="_a", schedule_date=today)
		fee = {"docstatus": 1, "posting_date": before, "due_date": before, "outstanding_amount": 77}
		self.raw("Sales Invoice", customer="_c", customer_name="C", student=one, **fee)

	def every_dashboard_in_every_period(self):
		for key in registry.for_reader():
			out = api.get(key)
			yield key, out
			if out["period"]:
				for period in PERIODS:
					if period != out["period"]["choice"]:
						yield key, {**api.get(key, period=period), "trend": None}

	def test_every_figure_equals_the_list_it_opens(self):
		self.fill()
		if "education" in registry.dashboards():
			self.fill_school()
		seen, made_elsewhere = 0, {"pct", "score"}
		for key, out in self.every_dashboard_in_every_period():
			items = [(i, i["fmt"]) for i in out["kpis"]]
			for panel in filter(None, (out["donut"], *out["panels"])):
				if panel["kind"] in ("bars", "donut"):
					items += [(i, panel["fmt"]) for i in panel["items"]]
			for trend in filter(None, (out["trend"], *(p for p in out["panels"] if p["kind"] == "trend"))):
				first = str(get_first_day(nowdate()))
				last = str(add_days(add_months(first, 1), -1))
				for s in trend["series"]:
					route = {
						**s["route"],
						"filters": {**s["route"]["filters"], s["date"]: ["between", [first, last]]},
					}
					items.append(
						({"label": s["name"], "value": s["values"][-1], "route": route}, trend["fmt"])
					)
			for item, fmt in items:
				route = item.get("route") or {}
				if not route.get("doctype") or fmt in made_elsewhere:
					continue
				if item["label"] in ("Average tenure", "Average presence (30 days)", "Net cash flow"):
					continue
				if "GST on" in item["label"] or (key == "gst" and item["label"].startswith("On ")):
					continue
				rows = frappe.get_list(route["doctype"], filters=route["filters"], fields=["*"], limit=0)
				sums = {len(rows)} if fmt == "num" else set()
				for f in frappe.get_meta(route["doctype"]).fields:
					if f.fieldtype in ("Currency", "Float") and (fmt != "num" or f.fieldtype == "Float"):
						sums.add(flt(sum(flt(r.get(f.fieldname)) for r in rows), 2))
				self.assertIn(flt(item["value"], 2), sums, (key, item["label"]))
				seen += 1
			for panel in out["panels"]:
				if (
					panel["kind"] == "rows"
					and (panel.get("route") or {}).get("doctype")
					and panel["title"] != "Late the longest"
				):
					rows = frappe.get_list(
						panel["route"]["doctype"], filters=panel["route"]["filters"], limit=0
					)
					self.assertEqual(len(rows), panel["count"], (key, panel["title"]))
		self.assertGreater(seen, 200)

	def test_a_month_counts_only_its_own(self):
		day = add_months(get_first_day(nowdate()), -1)
		before = api.get("finance")["trend"]["series"][0]["values"]
		self.raw("Sales Invoice", docstatus=1, posting_date=day, base_net_total=100)
		self.raw("Sales Invoice", docstatus=1, posting_date=add_days(day, 27), base_net_total=-30)
		self.raw("Sales Invoice", docstatus=2, posting_date=day, base_net_total=999)
		after = api.get("finance")["trend"]["series"][0]["values"]
		self.assertEqual([flt(a - b) for a, b in zip(after, before, strict=True)], [0] * 10 + [70, 0])

	def test_a_class_without_a_register_is_shown_until_it_is_marked(self):
		if "education" not in registry.dashboards():
			self.skipTest("Education is not installed")

		def missing():
			return next(k for k in api.get("education")["kpis"] if k["label"] == "Attendance not marked")[
				"value"
			]

		before, day = missing(), add_days(nowdate(), -1)
		lesson = {"schedule_date": day, "from_time": "10:00:00"}
		first = self.raw("Course Schedule", student_group="_g1", **lesson)
		self.raw("Course Schedule", student_group="_g2", **lesson)
		self.raw(
			"Course Schedule", student_group="_g3", **{**lesson, "schedule_date": add_days(nowdate(), 1)}
		)
		self.assertEqual(missing(), before + 2)
		mark = {"docstatus": 1, "status": "Present", "date": day}
		self.raw("Student Attendance", course_schedule=first, student_group="_g1", **mark)
		self.assertEqual(missing(), before + 1)
		self.raw("Student Attendance", student_group="_g2", **mark)
		self.assertEqual(missing(), before)

	def test_fees_of_a_school_from_either_document(self):
		if "education" not in registry.dashboards() or not frappe.db.exists("DocType", "Fees"):
			self.skipTest("Education is not installed")

		def late():
			kpi = next(k for k in api.get("education")["kpis"] if k["label"] == "Fees overdue")
			return kpi["route"]["doctype"], kpi["value"]

		doctype, before = late()
		bill = {
			"docstatus": 1,
			"student": "_s",
			"due_date": add_days(nowdate(), -1),
			"outstanding_amount": 50,
		}
		if doctype == "Sales Invoice":
			self.raw("Sales Invoice", customer="_c", **bill)
			self.assertEqual(late(), ("Sales Invoice", before + 50))
			before = 0
		self.raw("Fees", student_name="S", **bill)
		self.assertEqual(late(), ("Fees", before + 50))

	def test_gst_comes_from_the_lines_without_ineligible_bills(self):
		if "gst" not in registry.dashboards():
			self.skipTest("India Compliance is not installed")

		def now():
			return {k["label"]: k["value"] for k in api.get("gst")["kpis"]}

		before = now()
		for doctype, tax, more in (
			("Sales Invoice", 90, {}),
			("Purchase Invoice", 40, {}),
			("Purchase Invoice", 500, {"ineligibility_reason": "Ineligible As Per Section 17(5)"}),
		):
			name = self.raw(doctype, docstatus=1, posting_date=nowdate(), **more)
			self.raw(f"{doctype} Item", parent=name, parenttype=doctype, cgst_amount=tax, sgst_amount=tax)
		after = now()
		labels = ("GST on sales this month", "GST on purchases this month", "Difference this month")
		self.assertEqual([flt(after[x] - before[x]) for x in labels], [180, 80, 100])

	def test_companies(self):
		"""One company alone, and all of them added up in one currency at the day's rate."""
		mine = frappe.db.get_value("Company", self.company, "default_currency")
		paid = {"docstatus": 1, "posting_date": nowdate(), "base_net_total": 10}
		filters = {"docstatus": 1, "posting_date": nowdate()}
		before = Board().total("Sales Invoice", filters, "base_net_total")
		other = self.second_company("USD" if mine != "USD" else "EUR")
		currency = frappe.db.get_value("Company", other, "default_currency")
		self.raw("Sales Invoice", **{**paid, "company": other})
		self.addCleanup(frappe.cache.delete_keys, "cockpit_rate")
		with self.change_settings("Global Defaults", {"default_currency": mine}):
			frappe.db.set_default("currency", mine)
			# saving the settings empties the cache, so the rate comes after it
			frappe.cache.set_value(f"cockpit_rate:{currency}:{mine}:{nowdate()}", 80.0)
			frappe.cache.set_value(f"cockpit_rate:{mine}:{currency}:{nowdate()}", 1 / 80)
			for company, more in ((self.company, 0), (other, 10 - before), (ALL, 800)):
				board = Board(company)
				self.assertEqual(
					board.total("Sales Invoice", filters, "base_net_total"), before + more, company
				)
			self.assertEqual(Board(other).currency, currency)
			self.assertEqual(Board(ALL).currency, mine)
			self.assertEqual(Board(other).route("Sales Invoice", {})["filters"], {"company": other})

	def test_without_a_rate_nothing_is_added_up(self):
		mine = frappe.db.get_value("Company", self.company, "default_currency")
		currency = "USD" if mine != "USD" else "EUR"
		other = self.second_company(currency)
		for pair in (f"{currency}:{mine}", f"{mine}:{currency}"):
			frappe.cache.set_value(f"cockpit_rate:{pair}:{nowdate()}", 0.0)
		self.addCleanup(frappe.cache.delete_keys, "cockpit_rate")
		self.assertNotIn(ALL, [c.name for c in Board().companies])
		self.assertNotEqual(Board(ALL).selected, ALL)
		self.assertIn(other, [c.name for c in Board().companies])


class TestPeriods(CockpitCase):
	def sales(self, board=None, **more):
		board = board or Board(self.company, "month", "year")
		return board.kpi(
			"x", "cash", "Sales Invoice", {"docstatus": 1}, "base_net_total", date="posting_date", **more
		)

	def bill(self, date, amount):
		self.raw("Sales Invoice", docstatus=1, posting_date=date, base_net_total=amount)

	def test_a_figure_and_the_same_days_before(self):
		today, was = nowdate(), self.sales(good="up")
		self.bill(today, 70)
		self.bill(add_days(today, 1), 1000)
		self.bill(add_months(today, -12), 50)
		self.bill(add_days(add_months(today, -12), 1), 1000)
		now = self.sales(good="up")
		self.assertEqual((now["value"] - was["value"], now["before"] - (was["before"] or 0)), (70, 50))
		self.assertEqual((now["compared"], now["good"]), (True, "up"))
		rows = frappe.get_list(
			"Sales Invoice", filters=now["route"]["filters"], fields=["base_net_total"], limit=0
		)
		self.assertEqual(flt(sum(r.base_net_total for r in rows), 2), now["value"])

	def test_nothing_before_is_not_the_same_as_zero_before(self):
		frappe.db.delete("Sales Invoice", {"posting_date": between(*Board(period="month").before)})
		self.assertIsNone(self.sales()["before"])
		then = add_months(nowdate(), -12)
		self.bill(then, 40)
		self.bill(then, -40)
		self.assertEqual(self.sales()["before"], 0)

	def test_a_lead_of_this_afternoon_counts_today(self):
		def leads():
			return Board(period="month").kpi("x", "users", "Lead", date="creation")["value"]

		before = leads()
		self.raw("Lead", lead_name="_late", creation=f"{nowdate()} 23:30:00")
		self.assertEqual(leads(), before + 1)

	def test_a_figure_made_elsewhere_is_made_for_both_dates(self):
		self.bill(add_months(nowdate(), -12), 5)
		board, asked = Board(period="month"), []
		out = self.sales(board, value=lambda dates: asked.append(dates) or len(asked))
		self.assertEqual((out["value"], out["before"]), (1, 2))
		self.assertEqual(asked, [between(*board.dates), between(*board.before)])

	def test_a_win_rate_without_a_decision_is_not_zero(self):
		frappe.db.delete("Quotation")

		def rate():
			return next(k for k in api.get("sales")["kpis"] if k["label"] == "Quote win rate")

		self.assertIsNone(rate()["value"])
		for status in ("Ordered", "Lost"):
			self.raw("Quotation", docstatus=1, status=status, transaction_date=nowdate())
		self.assertEqual(rate()["value"], 50)
		self.assertNotIn("compared", rate())

	def test_who_may_not_read_companies_has_the_same_year(self):
		dates = Board(self.company).dates
		frappe.set_user(NOBODY)
		self.assertFalse(frappe.has_permission("Company", "read"))
		self.assertEqual(Board().dates, dates)

	def test_dates_that_overlap_are_not_compared(self):
		board = Board(self.company, "month")
		self.bill(add_days(nowdate(), -1), 5)
		board.before = (add_days(board.dates[0], -40), board.dates[0])
		self.bill(board.dates[0], 5)
		self.assertIsNone(self.sales(board)["before"])

	def test_every_tile_has_a_name_of_its_own(self):
		for key in registry.for_reader():
			labels = [k["label"] for k in api.get(key)["kpis"]]
			self.assertEqual(len(labels), len(set(labels)), (key, labels))

	def test_only_what_names_its_date_is_compared(self):
		plain = Board().kpi("x", "cash", "Sales Invoice", {"docstatus": 1}, spark="posting_date")
		self.assertNotIn("compared", plain)
		self.assertNotIn("compared", self.sales(compare=False))

	def test_the_choice_of_the_reader(self):
		out = api.get("finance", period="last_month", compare="before")["period"]
		self.assertEqual((out["choice"], out["compare"]), ("last_month", "before"))
		self.assertEqual(out["end"], str(add_days(get_first_day(nowdate()), -1)))
		wrong = api.get("finance", period="../x", compare="x")["period"]
		self.assertEqual((wrong["choice"], wrong["compare"], wrong["end"]), ("year", "year", nowdate()))
		self.assertIsNone(api.get("quality")["period"])


class TestWhoSeesWhat(CockpitCase):
	def test_only_dashboards_whose_documents_the_reader_may_read(self):
		frappe.set_user(HR)
		seen = set(registry.for_reader())
		hr = {"people", "attendance", "leave", "payroll"}
		self.assertEqual(seen & hr, hr if frappe.db.exists("DocType", "Salary Slip") else set())
		self.assertFalse({"finance", "cash", "sales", "gst"} & seen, seen)
		self.assertIsNone(api.get("finance"))
		frappe.set_user(NOBODY)
		self.assertFalse({"finance", "people", "payroll"} & set(registry.for_reader()))

	def test_figures_the_reader_may_not_know_are_left_out(self):
		frappe.set_user(HR)
		frappe.clear_messages()
		board = Board()
		self.assertIsNone(board.total("Sales Invoice", {}, "grand_total"))
		self.assertIsNone(board.kpi("x", "cash", "Sales Invoice", value=5))
		self.assertIsNone(board.bars("x", "Sales Invoice", "customer"))
		self.assertIsNone(board.rows("x", "Sales Invoice", {}, ["customer"], dict, "name"))
		self.assertIsNone(board.trend("x", [board.series("x", "Sales Invoice", "posting_date")]))
		self.assertIsNone(board.total("No Such Thing"))
		self.assertIsNone(board.total("Employee", {"no_such_field": 1}))
		self.assertFalse(frappe.local.message_log)

	def test_roles_and_the_switch(self):
		doc = frappe.get_doc("Cockpit Dashboard", "cash")
		doc.append("roles", {"role": "HR User"})
		doc.save()
		frappe.set_user(ACCOUNTS)
		self.assertNotIn("cash", registry.for_reader())
		self.assertIn("finance", registry.for_reader())
		frappe.set_user("Administrator")
		frappe.db.set_value("Cockpit Dashboard", "finance", "enabled", 0)
		self.assertIsNone(api.get("finance"))
		self.assertNotIn("finance", registry.placement().values())

	def test_own_words(self):
		frappe.db.set_value(
			"Cockpit Dashboard", "finance", {"custom_title": "Money", "custom_subtitle": "Ours"}
		)
		out = api.get("finance")
		self.assertEqual((out["title"], out["subtitle"]), ("Money", "Ours"))
		with self.change_settings("Cockpit Settings", {"brand": "Acme"}):
			self.assertTrue(api.get("executive")["title"].startswith("Acme · "))


class TestDesk(CockpitCase):
	def test_a_dashboard_is_on_top_and_the_workspace_is_unchanged(self):
		row = frappe.db.get_value("Workspace", "Selling", ["content", "modified"])
		page = {"name": "Selling", "public": 1, "content": row[0]}
		boot = frappe._dict(workspaces={"pages": [page, {"name": "Selling", "public": 0, "content": "[]"}]})
		desk.extend_bootinfo(boot)
		desk.extend_bootinfo(boot)
		blocks = json.loads(page["content"])
		self.assertEqual(blocks[0]["data"]["custom_block_name"], "Cockpit sales")
		self.assertEqual(blocks[1:], json.loads(row[0]))
		self.assertEqual(boot.workspaces["pages"][1]["content"], "[]")
		items = desk.get_desktop_page(json.dumps({"name": "Selling", "title": "Selling", "public": 1}))[
			"custom_blocks"
		]["items"]
		self.assertEqual([i.custom_block_name for i in items], ["Cockpit sales"])
		self.assertEqual(frappe.db.get_value("Workspace", "Selling", ["content", "modified"]), row)
		frappe.set_user(NOBODY)
		items = desk.get_desktop_page(json.dumps({"name": "Selling", "title": "Selling", "public": 1}))[
			"custom_blocks"
		]["items"]
		self.assertEqual(items, [])

	def test_the_clients_own_dashboard_comes_before_the_standard_one(self):
		own = registry.dashboard("mine", "Mine", "client_app.x.make", ["Payments"], ["Payment Entry"])
		hooks = {"cockpit_dashboards": ["cockpit.dashboards.DASHBOARDS", "x"]}
		get_hooks, get_attr = frappe.get_hooks, frappe.get_attr
		self.patch(frappe, "get_hooks", lambda h=None, *a, **k: hooks.get(h) or get_hooks(h, *a, **k))
		self.patch(frappe, "get_attr", lambda p: [own] if p == "x" else get_attr(p))
		setup.sync()
		self.assertEqual(registry.placement()["Payments"], "mine")
		frappe.db.set_value("Cockpit Dashboard", "mine", "enabled", 0)
		self.assertEqual(registry.placement()["Payments"], "cash")

	def patch(self, where, name, value):
		old = getattr(where, name)
		setattr(where, name, value)
		self.addCleanup(setattr, where, name, old)

	def test_sync_keeps_what_the_site_changed_and_removes_what_is_gone(self):
		doc = frappe.get_doc("Cockpit Dashboard", "sales")
		doc.update(
			{"enabled": 0, "workspaces": [{"workspace": "Home"}], "roles": [{"role": "Sales Manager"}]}
		)
		doc.save()
		frappe.new_doc("Cockpit Dashboard", title="Old").insert(set_name="old_one")
		frappe.new_doc("Custom HTML Block", html="x").insert(set_name="Cockpit old_one")
		setup.sync()
		doc.reload()
		self.assertEqual(
			(doc.enabled, [w.workspace for w in doc.workspaces], [r.role for r in doc.roles]),
			(0, ["Home"], ["Sales Manager"]),
		)
		self.assertFalse(frappe.db.exists("Cockpit Dashboard", "old_one"))
		self.assertFalse(frappe.db.exists("Custom HTML Block", "Cockpit old_one"))

	def test_uninstall_leaves_nothing(self):
		setup.before_uninstall()
		self.assertFalse(frappe.db.count("Cockpit Dashboard"))
		self.assertFalse(frappe.db.count("Custom HTML Block", {"name": ["like", "Cockpit %"]}))

	def test_refresh_is_not_too_fast(self):
		doc = frappe.get_doc("Cockpit Settings")
		doc.refresh_every = 5
		self.assertRaises(frappe.ValidationError, doc.save)

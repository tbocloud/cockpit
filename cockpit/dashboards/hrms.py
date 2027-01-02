from frappe import _
from frappe.utils import add_days, cint, flt, get_first_day, get_last_day, getdate

from cockpit.board import between, day, optional
from cockpit.dashboards.erpnext import AMBER, BLUE, CYAN, DONE, GREEN, GREY, PINK, RED, TEAL, VIOLET, many

ACTIVE = {"status": "Active"}
PRESENT = {"docstatus": 1, "status": ["in", ["Present", "Work From Home", "Half Day"]]}
ASKED = {"docstatus": 0, "status": "Open"}


def away(b) -> dict:
	return {"docstatus": 1, "status": "Approved", "from_date": ["<=", b.today], "to_date": [">=", b.today]}


def on_leave_today(b):
	return b.kpi(_("On leave today"), "cal", "Leave Application", away(b), color=VIOLET)


def requests(b):
	return b.kpi(
		_("Leave requests"),
		"clock",
		"Leave Application",
		ASKED,
		color=PINK,
		note=_("waiting for an answer"),
		now=True,
		key="leave_requests",
	)


def people(b) -> dict:
	staff = b.list(
		"Employee", ACTIVE, ["name", "employee_name", "designation", "date_of_joining", "date_of_birth"]
	)
	known = staff is not None  # not when a field of it is masked for the reader
	staff, today = staff or [], getdate(b.today)
	since = [(today - s.date_of_joining).days for s in staff if s.date_of_joining]
	born = [s for s in staff if s.date_of_birth and s.date_of_birth.month == today.month]
	worked = [
		s
		for s in staff
		if s.date_of_joining
		and s.date_of_joining.month == today.month
		and s.date_of_joining.year < today.year
	]
	parties = [(s.date_of_birth.day, s, "🎂 " + s.date_of_birth.strftime("%-d %b")) for s in born]
	parties += [
		(
			s.date_of_joining.day,
			s,
			"🏅 "
			+ (_("1 year") if (n := today.year - s.date_of_joining.year) == 1 else _("{0} years").format(n)),
		)
		for s in worked
	]
	parties.sort(key=lambda p: (p[0], p[1].employee_name or ""))
	return {
		"kpis": [
			b.kpi(_("Active employees"), "users", "Employee", ACTIVE, now=True, key="active_employees"),
			b.kpi(
				_("Present today"), "check", "Attendance", {**PRESENT, "attendance_date": b.today}, color=TEAL
			),
			on_leave_today(b),
			b.kpi(
				_("Joined"),
				"bolt",
				"Employee",
				color=GREEN,
				date="date_of_joining",
				key="joined",
				why=("designation", "branch"),
			),
			b.kpi(
				_("Left"),
				"alert",
				"Employee",
				{"status": "Left"},
				color=RED,
				date="relieving_date",
				good="down",
				key="left",
				why=("designation", "branch"),
			),
			b.kpi(
				_("Average tenure"),
				"clock",
				"Employee",
				{**ACTIVE, "date_of_joining": ["is", "set"]},
				value=flt(sum(since) / len(since) / 365.25, 1) if since else 0,
				color=BLUE,
				note=_("years, active staff"),
			)
			if known
			else None,
			b.kpi(
				_("Birthdays this month"),
				"cal",
				"Employee",
				{"name": ["in", [s.name for s in born] or [""]]},
				color=PINK,
			)
			if known
			else None,
			requests(b),
		],
		"trend": b.trend(
			_("Joined and left · 24 months"),
			[
				b.series(_("Joined"), "Employee", "date_of_joining", color=GREEN, bars=True, n=24),
				b.series(
					_("Left"), "Employee", "relieving_date", {"status": "Left"}, color=RED, bars=True, n=24
				),
			],
			n=24,
		),
		"donut": b.donut(_("Active by gender"), "Employee", "gender", ACTIVE, center=_("people")),
		"panels": [
			b.bars(_("Active by designation"), "Employee", "designation", ACTIVE),
			b.by_branch(_("Active by branch"), "Employee", ACTIVE),
			{
				"kind": "rows",
				"title": _("Celebrations this month"),
				"items": [
					{
						"line1": s.employee_name,
						"line2": s.designation or "",
						"text": text,
						"route": {"form": ["Employee", s.name]},
					}
					for _day, s, text in parties[:7]
				],
				"count": len(parties),
				"empty": _("No birthday or work anniversary this month."),
			}
			if known
			else None,
		],
	}


@optional
def _marked_days(b, filters) -> int:
	return len(b.group("Attendance", filters, by=["attendance_date"]))


def attendance(b) -> dict:
	marked = b.list("Attendance", {**DONE, "attendance_date": b.today}, ["employee"])
	names = [m.employee for m in marked or []]
	punches = {"time": between(b.today, b.today)}
	month = between(add_days(b.today, -29), b.today)
	used = b.total("Employee Checkin", {"time": between(add_days(b.today, -29), b.today)})
	punched = b.list("Employee Checkin", punches, ["employee"])
	came = {p.employee for p in punched or []}
	here = b.total("Attendance", {**PRESENT, "attendance_date": month})
	days = _marked_days(b, {**PRESENT, "attendance_date": month})
	return {
		"kpis": [
			b.kpi(_("Active employees"), "users", "Employee", ACTIVE, now=True, key="active_employees"),
			b.kpi(
				_("Present today"),
				"check",
				"Attendance",
				{**PRESENT, "attendance_date": b.today},
				color=GREEN,
			),
			b.kpi(
				_("Checked in today"),
				"bolt",
				"Employee",
				{"name": ["in", [*came] or [""]]},
				color=TEAL,
				note=many(b, _("{0} punches"), "Employee Checkin", punches),
			)
			if used and punched is not None
			else None,
			b.kpi(
				_("Came late today"),
				"clock",
				"Attendance",
				{**DONE, "attendance_date": b.today, "late_entry": 1},
				color=AMBER,
			),
			on_leave_today(b),
			b.kpi(
				_("Not marked today"),
				"alert",
				"Employee",
				{**ACTIVE, "name": ["not in", names]} if names else ACTIVE,
				color=RED,
			)
			if marked is not None
			else None,
			b.kpi(
				_("Average presence (30 days)"),
				"target",
				"Attendance",
				{**PRESENT, "attendance_date": month},
				value=flt(cint(here) / days, 1) if days else 0,
				color=BLUE,
				note=_("people per marked day"),
			)
			if days is not None
			else None,
			requests(b),
		],
		"trend": b.trend(
			_("Days present and absent · 12 months"),
			[
				b.series(_("Present"), "Attendance", "attendance_date", PRESENT, color=GREEN, bars=True),
				b.series(
					_("Absent"),
					"Attendance",
					"attendance_date",
					{**DONE, "status": "Absent"},
					color=RED,
					bars=True,
				),
			],
		),
		"donut": b.donut(
			_("Attendance · last 30 days"),
			"Attendance",
			"status",
			{**DONE, "attendance_date": month},
			center=_("days"),
			colors={
				"Present": GREEN,
				"Work From Home": TEAL,
				"Half Day": AMBER,
				"On Leave": VIOLET,
				"Absent": RED,
			},
		),
		"panels": [
			b.bars(_("Staff by department"), "Employee", "department", ACTIVE),
			b.by_branch(_("Staff by branch"), "Employee", ACTIVE),
			leaves(b, _("Away today"), away(b), "to_date", _("Nobody is on leave.")),
			b.rows(
				_("Latest check-ins"),
				"Employee Checkin",
				{},
				["employee_name", "time", "log_type"],
				lambda r: {
					"line1": r.employee_name,
					"line2": f"{day(r.time.date())}, {r.time.strftime('%H:%M')}",
					"text": _(r.log_type or ""),
				},
				"time desc",
				7,
			)
			if used
			else None,
		],
	}


def leaves(b, title, filters, order_by, empty):
	return b.rows(
		title,
		"Leave Application",
		filters,
		["employee_name", "leave_type", "from_date", "to_date", "total_leave_days", "docstatus"],
		lambda r: {
			"line1": r.employee_name,
			"line2": " · ".join(
				(
					_(r.leave_type),
					day(r.from_date)
					if r.from_date == r.to_date
					else f"{day(r.from_date)} → {day(r.to_date)}",
				)
			),
			"text": _("{0} d").format(f"{flt(r.total_leave_days):g}"),
			"pill": "" if r.docstatus else _("waiting"),
		},
		order_by,
		7,
		empty,
	)


def leave(b) -> dict:
	approved = {"docstatus": 1, "status": "Approved"}
	taken = {**approved, "from_date": b.period}
	soon = {
		**approved,
		"from_date": between(add_days(b.today, 1), add_days(b.today, 30)),
	}
	days = "total_leave_days"
	return {
		"kpis": [
			b.kpi(
				_("Applications"),
				"doc",
				"Leave Application",
				{"docstatus": ["<", 2]},
				spark="from_date",
				date="from_date",
				key="leave_applications",
				why=("department", "branch"),
			),
			b.kpi(
				_("Days taken"),
				"cal",
				"Leave Application",
				approved,
				days,
				color=AMBER,
				fmt="days",
				date="from_date",
				key="leave_days",
				why=("department", "branch"),
			),
			requests(b),
			on_leave_today(b),
			b.kpi(_("Starting in 30 days"), "bolt", "Leave Application", soon, color=TEAL),
		],
		"trend": b.trend(
			_("Leave days · 12 months"),
			[
				b.series(
					_("Days"),
					"Leave Application",
					"from_date",
					approved,
					days,
					AMBER,
					bars=True,
				)
			],
			"days",
		),
		"donut": b.donut(
			_("Days by leave type · in the period"),
			"Leave Application",
			"leave_type",
			taken,
			days,
			_("days"),
		),
		"panels": [
			b.bars(
				_("Most leave days · in the period"),
				"Leave Application",
				"employee",
				taken,
				days,
				label="employee_name",
				fmt="days",
			),
			leaves(b, _("Away today"), away(b), "to_date", _("Nobody is on leave.")),
			leaves(
				b,
				_("Waiting for an answer"),
				ASKED,
				"from_date",
				_("No request is waiting."),
			),
		],
	}


def payroll(b) -> dict:
	last = b.list("Salary Slip", DONE, ["start_date"], "start_date desc", 1)
	known = last is not None  # not when the month is masked for the reader
	start = get_first_day(last[0].start_date if last else b.today)
	month = {**DONE, "start_date": between(start, get_last_day(start))}
	name = getdate(start).strftime("%B %Y")
	return {
		"kpis": [
			*(
				[
					b.kpi(_("Net pay"), "cash", "Salary Slip", month, "base_net_pay", note=name),
					b.kpi(
						_("Gross pay"),
						"chart",
						"Salary Slip",
						month,
						"base_gross_pay",
						color=VIOLET,
						note=name,
					),
					b.kpi(
						_("Deductions"),
						"alert",
						"Salary Slip",
						month,
						"base_total_deduction",
						color=RED,
						note=name,
					),
					b.kpi(_("Salary slips"), "doc", "Salary Slip", month, color=GREEN, note=name),
				]
				if known
				else []
			),
			b.kpi(
				_("Gross pay in the period"),
				"chart",
				"Salary Slip",
				DONE,
				"base_gross_pay",
				color=TEAL,
				spark="start_date",
				date="start_date",
				key="gross_pay",
				why=("department", "branch"),
			),
			b.kpi(
				_("Slips not submitted"),
				"clock",
				"Salary Slip",
				{"docstatus": 0},
				color=AMBER,
				now=True,
				key="draft_salary_slips",
			),
		],
		"trend": b.trend(
			_("Payroll cost · 12 months"),
			[
				b.series(_("Gross"), "Salary Slip", "start_date", DONE, "base_gross_pay", VIOLET, bars=True),
				b.series(_("Net"), "Salary Slip", "start_date", DONE, "base_net_pay", bars=True),
			],
			"money",
		),
		"donut": b.donut(
			_("Net pay by department, {0}").format(name),
			"Salary Slip",
			"department",
			month,
			"base_net_pay",
			_("net pay"),
		),
		"panels": [
			b.bars(
				_("Net pay by employee, {0}").format(name),
				"Salary Slip",
				"employee",
				month,
				"base_net_pay",
				label="employee_name",
			),
			b.by_branch(_("Net pay by branch, {0}").format(name), "Salary Slip", month, "base_net_pay"),
			b.rows(
				_("Latest payroll runs"),
				"Payroll Entry",
				{"docstatus": ["<", 2]},
				["start_date", "end_date", "status"],
				lambda r: {
					"line1": f"{day(r.start_date)} → {day(r.end_date)}",
					"line2": r.name,
					"text": _(r.status or ""),
				},
				"start_date desc, creation desc",
				empty=_("No payroll run yet."),
			),
		],
	}


def expense(b) -> dict:
	waiting = {"docstatus": 0, "approval_status": "Draft"}
	approved = {"docstatus": 1, "approval_status": "Approved"}
	period = {**approved, "posting_date": b.period}
	unpaid = {"docstatus": 1, "status": ["in", ["Unpaid", "Partially Paid"]]}
	claimed, allowed = "base_total_claimed_amount", "base_total_sanctioned_amount"
	advances = {"docstatus": 1, "status": ["in", ["Paid", "Partially Paid"]]}
	paid = b.total("Employee Advance", advances, "base_paid_amount")
	return {
		"kpis": [
			b.kpi(
				_("Waiting for approval"),
				"clock",
				"Expense Claim",
				waiting,
				claimed,
				color=AMBER,
				note=many(b, _("{0} claims"), "Expense Claim", waiting),
				now=True,
				key="claims_waiting",
			),
			b.kpi(
				_("Approved"),
				"check",
				"Expense Claim",
				approved,
				allowed,
				color=GREEN,
				spark="posting_date",
				date="posting_date",
				key="claims_approved",
				why=("department", "branch"),
			),
			b.kpi(
				_("Approved, not fully paid"),
				"alert",
				"Expense Claim",
				unpaid,
				color=RED,
				note=b.money(b.total("Expense Claim", unpaid, allowed)),
				now=True,
				key="claims_unpaid",
			),
			b.kpi(
				_("Advances not yet claimed"),
				"bolt",
				"Employee Advance",
				advances,
				color=VIOLET,
				note=_("{0} paid out").format(b.money(paid)) if paid is not None else "",
				now=True,
				key="open_advances",
			),
		],
		"trend": b.trend(
			_("Claims and advances · 12 months"),
			[
				b.series(_("Claims"), "Expense Claim", "posting_date", approved, allowed),
				b.series(
					_("Advances"),
					"Employee Advance",
					"posting_date",
					{"docstatus": 1},
					"base_paid_amount",
					VIOLET,
				),
			],
			"money",
		),
		"donut": b.donut(
			_("Claim status"),
			"Expense Claim",
			"status",
			{"docstatus": ["<", 2]},
			center=_("claims"),
			colors={
				"Paid": GREEN,
				"Partially Paid": TEAL,
				"Unpaid": RED,
				"Draft": GREY,
				"Rejected": PINK,
				"Submitted": BLUE,
			},
		),
		"panels": [
			b.bars(
				_("Most claimed · in the period"),
				"Expense Claim",
				"employee",
				period,
				allowed,
				label="employee_name",
			),
			b.by_branch(_("Approved by branch · in the period"), "Expense Claim", period, allowed),
			b.rows(
				_("Waiting the longest"),
				"Expense Claim",
				waiting,
				["employee_name", "posting_date", claimed],
				lambda r: {
					"line1": r.employee_name,
					"line2": f"{r.name} · {day(r.posting_date)}",
					"value": r[claimed],
				},
				"posting_date, creation",
				empty=_("Nothing is waiting."),
			),
		],
	}


def recruitment(b) -> dict:
	coming = {"docstatus": ["<", 2], "status": "Pending", "scheduled_on": [">=", b.today]}
	offers = {"docstatus": ["<", 2]}
	return {
		"kpis": [
			b.kpi(_("Open positions"), "target", "Job Opening", {"status": "Open"}),
			b.kpi(
				_("New applicants"),
				"users",
				"Job Applicant",
				{"status": "Open"},
				color=VIOLET,
				note=_("not answered yet"),
				spark="creation",
			),
			b.kpi(_("Shortlisted"), "check", "Job Applicant", {"status": "Shortlisted"}, color=TEAL),
			b.kpi(_("Interviews to come"), "cal", "Interview", coming, color=AMBER),
			b.kpi(
				_("Offers waiting"),
				"clock",
				"Job Offer",
				{**offers, "status": "Awaiting Response"},
				color=GREEN,
				note=many(b, _("{0} accepted"), "Job Offer", {**offers, "status": "Accepted"}),
			),
		],
		"trend": b.trend(
			_("Applicants · 12 months"),
			[b.series(_("Applicants"), "Job Applicant", "creation", color=VIOLET, bars=True)],
		),
		"donut": b.donut(_("Applicant status"), "Job Applicant", "status", center=_("applicants")),
		"panels": [
			b.bars(_("Applicants by job"), "Job Applicant", "job_title"),
			b.bars(_("Applicants by source"), "Job Applicant", "source"),
			b.rows(
				_("Next interviews"),
				"Interview",
				coming,
				["job_applicant", "scheduled_on", "designation"],
				lambda r: {
					"line1": r.job_applicant,
					"line2": " · ".join(filter(None, (day(r.scheduled_on), r.designation))),
				},
				"scheduled_on, creation",
				empty=_("No interview is planned."),
			),
		],
	}


def performance(b) -> dict:
	going = {"status": ["in", ["Pending", "In Progress"]]}
	return {
		"kpis": [
			b.kpi(
				_("Goals in progress"),
				"check",
				"Goal",
				going,
				color=VIOLET,
				note=many(b, _("{0} completed"), "Goal", {"status": "Completed"}),
				now=True,
				key="open_goals",
			),
			b.kpi(
				_("Average progress"),
				"chart",
				"Goal",
				going,
				"progress",
				"AVG",
				color=AMBER,
				fmt="pct",
				note=_("goals in progress"),
			),
			b.kpi(
				_("Goals past their date"),
				"alert",
				"Goal",
				{**going, "end_date": ["<", b.today]},
				color=RED,
				now=True,
				key="late_goals",
			),
			b.kpi(
				_("Appraisals"),
				"doc",
				"Appraisal",
				{"docstatus": 1},
				note=many(b, _("{0} not submitted"), "Appraisal", {"docstatus": 0}),
				date="end_date",
				key="appraisals",
				why=("department",),
			),
			b.kpi(
				_("Average final score"),
				"target",
				"Appraisal",
				{"docstatus": 1, "final_score": [">", 0]},
				"final_score",
				"AVG",
				color=GREEN,
				fmt="score",
			),
			b.kpi(_("Feedback given"), "users", "Employee Performance Feedback", DONE, color=TEAL),
		],
		"trend": b.trend(
			_("Appraisals and feedback · 12 months"),
			[
				b.series(_("Appraisals"), "Appraisal", "creation", DONE, color=GREEN, bars=True),
				b.series(_("Feedback"), "Employee Performance Feedback", "creation", DONE, bars=True),
			],
		),
		"donut": b.donut(
			_("Goals by status"),
			"Goal",
			"status",
			center=_("goals"),
			colors={"Completed": GREEN, "In Progress": CYAN, "Pending": AMBER, "Closed": GREY},
		),
		"panels": [
			b.bars(_("Goals in progress by person"), "Goal", "employee", going, label="employee_name"),
			b.bars(_("Appraisals by department"), "Appraisal", "department", DONE),
			b.rows(
				_("Goals nearest their date"),
				"Goal",
				{**going, "end_date": ["is", "set"]},
				["goal_name", "employee_name", "end_date", "progress"],
				lambda r: {
					"line1": r.goal_name or r.name,
					"line2": f"{r.employee_name} · {day(r.end_date)}",
					"text": f"{flt(r.progress):.0f}%",
					"pill": _("past its date") if r.end_date < getdate(b.today) else "",
				},
				"end_date",
				empty=_("No goal has a date yet."),
			),
		],
	}

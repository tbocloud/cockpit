"""Schools, colleges and academies with the Education app."""

from frappe import _
from frappe.utils import add_days, getdate, nowtime, to_timedelta

from cockpit.board import between, optional
from cockpit.dashboards.erpnext import AMBER, BLUE, DONE, GREEN, PINK, RED, TEAL, VIOLET, bills, overdue

STATUS_COLORS = {"Applied": AMBER, "Approved": BLUE, "Admitted": GREEN, "Rejected": RED}


def education(b, money=True) -> dict:
	"""`money=False` leaves the fees out, for a client whose fees have a dashboard of their own."""
	active = {"enabled": 1}
	week = {**DONE, "date": between(add_days(b.today, -6), b.today)}
	month = {**DONE, "date": between(add_days(b.today, -29), b.today)}
	fees = _fees(b) if money else {"kpis": [], "panels": []}
	return {
		"kpis": [
			b.kpi(_("Active students"), "users", "Student", active, now=True, key="active_students"),
			b.kpi(
				_("Applications waiting"),
				"doc",
				"Student Applicant",
				{"application_status": "Applied"},
				color=PINK,
				now=True,
				key="applications_waiting",
			),
			b.kpi(
				_("Admissions"),
				"bolt",
				"Program Enrollment",
				DONE,
				color=GREEN,
				spark="enrollment_date",
				date="enrollment_date",
				good="up",
				key="admissions",
				why=("program",),
			),
			b.kpi(
				_("Batches and groups"),
				"box",
				"Student Group",
				{"disabled": 0},
				color=VIOLET,
				now=True,
				key="student_groups",
			),
			b.kpi(_("Classes today"), "cal", "Course Schedule", {"schedule_date": b.today}, color=TEAL),
			_presence(b, week),
			b.kpi(
				_("Absent today"),
				"alert",
				"Student Attendance",
				{**DONE, "date": b.today, "status": "Absent"},
				color=RED,
			),
			_not_marked(b, week),
			*fees["kpis"],
		],
		"trend": b.trend(
			_("Applications and admissions · 12 months"),
			[
				b.series(_("Applications"), "Student Applicant", "application_date", color=VIOLET, bars=True),
				b.series(
					_("Admissions"), "Program Enrollment", "enrollment_date", DONE, color=GREEN, bars=True
				),
			],
		),
		"donut": b.donut(
			_("Applications by status"),
			"Student Applicant",
			"application_status",
			center=_("applications"),
			colors=STATUS_COLORS,
		),
		"panels": [
			_classes_today(b),
			b.bars(
				_("Admissions by program · 12 months"),
				"Program Enrollment",
				"program",
				{**DONE, "enrollment_date": b.last_12_months},
			),
			b.bars(
				_("Absent the most · 30 days"),
				"Student Attendance",
				"student",
				{**month, "status": "Absent"},
				label="student_name",
			),
			b.trend(
				_("Attendance · 12 months"),
				[
					b.series(
						_("Present"),
						"Student Attendance",
						"date",
						{**DONE, "status": "Present"},
						color=GREEN,
						bars=True,
					),
					b.series(
						_("Absent"),
						"Student Attendance",
						"date",
						{**DONE, "status": "Absent"},
						color=RED,
						bars=True,
					),
				],
			),
			_exams(b),
			*fees["panels"],
		],
	}


def _presence(b, week):
	present = b.total("Student Attendance", {**week, "status": "Present"})
	marked = {**week, "status": ["in", ["Present", "Absent"]]}
	n = b.total("Student Attendance", marked)
	return b.kpi(
		_("Attendance, 7 days"),
		"target",
		"Student Attendance",
		marked,
		value=round(present * 100 / n) if n else 0,
		fmt="pct",
		color=BLUE,
		note=_("{0} of {1} present").format(f"{present:,}", f"{n:,}") if n else _("nothing marked yet"),
	)


def _not_marked(b, week):
	names = _unmarked_classes(b, week)
	if names is None:
		return None
	return b.kpi(
		_("Attendance not marked"),
		"clock",
		"Course Schedule",
		{"name": ["in", names or [""]]},
		color=AMBER,
		note=_("classes of the last 7 days"),
	)


@optional
def _unmarked_classes(b, week) -> list[str] | None:
	"""Classes that have begun and have no register, neither for the class nor for the group that day."""
	saved = b.group("Student Attendance", week, by=["course_schedule", "student_group", "date"])
	classes = {r.course_schedule for r in saved if r.course_schedule}
	days = {(r.student_group, r.date) for r in saved if not r.course_schedule}
	today, now = getdate(b.today), to_timedelta(nowtime())
	fields = ["name", "student_group", "schedule_date", "from_time"]
	planned = b.list("Course Schedule", {"schedule_date": week["date"]}, fields)
	if planned is None:
		return None
	return [
		r.name
		for r in planned
		if r.name not in classes
		and (r.student_group, r.schedule_date) not in days
		and (r.schedule_date < today or (r.from_time is not None and r.from_time <= now))
	]


def _classes_today(b):
	return b.rows(
		_("Classes today"),
		"Course Schedule",
		{"schedule_date": b.today},
		["course", "student_group", "instructor_name", "room", "from_time"],
		lambda r: {
			"line1": r.course or r.student_group,
			"line2": " · ".join(filter(None, (r.student_group, r.instructor_name, r.room))),
			"text": _clock(r.from_time),
		},
		"from_time, name",
		empty=_("No class today."),
	)


def _exams(b):
	"""Only for those who plan their exams here."""
	if not b.total("Assessment Plan", DONE):
		return None
	return b.rows(
		_("Next exams"),
		"Assessment Plan",
		{**DONE, "schedule_date": [">=", b.today]},
		["assessment_name", "course", "student_group", "schedule_date"],
		lambda r: {
			"line1": r.assessment_name or r.course,
			"line2": " · ".join(filter(None, (r.course, r.student_group))),
			"text": getdate(r.schedule_date).strftime("%-d %b"),
		},
		"schedule_date, name",
		empty=_("No exam is planned."),
	)


def _fees(b) -> dict:
	"""Fees are Sales Invoices of a student; a site that still makes Fees documents is counted by those."""
	if b.total("Fees", DONE):
		doctype, party, only = "Fees", "student", {}
	else:
		doctype, party, only = "Sales Invoice", "customer", {"student": ["is", "set"], "is_return": 0}
	unpaid = {**DONE, **only, "outstanding_amount": [">", 0]}
	late = {**overdue(b), **only}
	if b.total(doctype, unpaid) is None:
		return {"kpis": [], "panels": []}
	return {
		"kpis": [
			b.kpi(_("Unpaid fees"), "cash", doctype, unpaid, "outstanding_amount", color=VIOLET),
			b.kpi(_("Fees overdue"), "alert", doctype, late, "outstanding_amount", color=RED),
		],
		"panels": [bills(b, _("Overdue fees"), doctype, party, late, _("Nobody is late."))],
	}


def _clock(time) -> str:
	if time is None:
		return ""
	minutes = int(time.total_seconds()) // 60
	return f"{minutes // 60:02d}:{minutes % 60:02d}"

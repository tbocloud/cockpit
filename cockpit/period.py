"""The dates of a period, and the earlier dates it is fairly compared with.

A current period ends today and stands against the same days; whole months stand against whole months."""

import frappe
from frappe.utils import add_days, add_months, get_first_day, getdate

MONTHS = {"month": 1, "quarter": 3, "year": 12}
PERIODS = (*MONTHS, *(f"last_{name}" for name in MONTHS))
COMPARE = ("year", "before")  # the same days last year, or the period before


def span(period, today, year_start) -> tuple:
	"""The first and the last day. Quarters are counted from the start of the financial year."""
	length = MONTHS[period.removeprefix("last_")]
	if length == 1:
		start = get_first_day(today)
	else:
		start = year_start
		while add_months(start, length) <= today:
			start = add_months(start, length)
	if period.startswith("last_"):
		return getdate(add_months(start, -length)), getdate(add_days(start, -1))
	return getdate(start), getdate(today)


def earlier(period, compare, start, end) -> tuple:
	length = MONTHS[period.removeprefix("last_")]
	back = 12 if compare == "year" else length
	first = add_months(start, -back)
	for months in range(1, length + 1):
		# 30 June stands for the end of a quarter, not for day 30
		if add_days(add_months(start, months), -1) == end:
			return getdate(first), getdate(add_days(add_months(first, months), -1))
	return getdate(first), getdate(add_months(end, -back))


def year_start(today, companies):
	"""The first day of the financial year if all the companies share one, else 1 January."""
	starts = {_fiscal_start(today, company) for company in companies}
	start = starts.pop() if len(starts) == 1 else None
	return start or getdate(f"{getdate(today).year}-01-01")


def _fiscal_start(today, company):
	if not frappe.db.exists("DocType", "Fiscal Year"):
		return None
	from erpnext.accounts.utils import get_fiscal_years

	found = get_fiscal_years(today, company=company, as_dict=True, raise_on_missing=False)
	return getdate(found[0].year_start_date) if found else None

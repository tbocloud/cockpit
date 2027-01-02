from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate

from cockpit.period import COMPARE, PERIODS, earlier, span, year_start

# today, period, the span, the same days last year, the period before; the financial year starts on 1 April
CASES = (
	("2027-01-02", "year", "2026-04-01 2027-01-02", "2025-04-01 2026-01-02", "2025-04-01 2026-01-02"),
	("2027-01-02", "quarter", "2027-01-01 2027-01-02", "2026-01-01 2026-01-02", "2026-10-01 2026-10-02"),
	("2027-01-02", "last_quarter", "2026-10-01 2026-12-31", "2025-10-01 2025-12-31", "2026-07-01 2026-09-30"),
	("2027-03-31", "month", "2027-03-01 2027-03-31", "2026-03-01 2026-03-31", "2027-02-01 2027-02-28"),
	("2028-02-29", "month", "2028-02-01 2028-02-29", "2027-02-01 2027-02-28", "2028-01-01 2028-01-31"),
	("2026-06-30", "quarter", "2026-04-01 2026-06-30", "2025-04-01 2025-06-30", "2026-01-01 2026-03-31"),
	("2026-06-29", "quarter", "2026-04-01 2026-06-29", "2025-04-01 2025-06-29", "2026-01-01 2026-03-29"),
	("2029-02-28", "month", "2029-02-01 2029-02-28", "2028-02-01 2028-02-29", "2029-01-01 2029-01-31"),
	("2028-03-10", "last_month", "2028-02-01 2028-02-29", "2027-02-01 2027-02-28", "2028-01-01 2028-01-31"),
	("2027-01-02", "last_year", "2025-04-01 2026-03-31", "2024-04-01 2025-03-31", "2024-04-01 2025-03-31"),
)


def dates(text):
	return tuple(getdate(d) for d in text.split())


class TestPeriod(IntegrationTestCase):
	def test_the_dates_of_a_period_and_of_the_one_it_stands_against(self):
		for today, period, now, last_year, before in CASES:
			year = int(today[:4]) - (today[5:] < "04-01")
			first = getdate(f"{year}-04-01")
			with self.subTest(today=today, period=period):
				found = span(period, getdate(today), first)
				self.assertEqual(found, dates(now))
				self.assertEqual(earlier(period, "year", *found), dates(last_year))
				self.assertEqual(earlier(period, "before", *found), dates(before))

	def test_every_choice_gives_two_spans_that_do_not_overlap(self):
		for period in PERIODS:
			for compare in COMPARE:
				start, end = span(period, getdate("2027-01-02"), getdate("2026-07-16"))
				a, z = earlier(period, compare, start, end)
				self.assertTrue(a <= z < start <= end, (period, compare))

	def test_the_financial_year_of_the_companies(self):
		years = {"A": "2026-04-01", "B": "2026-07-01", "C": None}

		def found(date, company, **_more):
			return [frappe._dict(year_start_date=getdate(years[company]))] if years[company] else []

		with patch("erpnext.accounts.utils.get_fiscal_years", found):
			today = getdate("2027-01-02")
			for companies, start in (
				(["A"], "2026-04-01"),
				(["A", "A"], "2026-04-01"),
				(["A", "B"], "2027-01-01"),
				(["A", "C"], "2027-01-01"),
				(["C"], "2027-01-01"),
				([], "2027-01-01"),
			):
				self.assertEqual(year_start(today, companies), getdate(start), companies)

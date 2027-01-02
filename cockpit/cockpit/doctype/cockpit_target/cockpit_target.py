from math import isfinite

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

MONTHS = [f"month_{n}" for n in range(1, 13)]


class CockpitTarget(Document):
	def validate(self):
		if self.year_start:
			if getdate(self.year_start).day != 1:
				frappe.throw(_("A target needs a financial year that starts on the first day of a month."))
			self.amount = flt(sum(flt(self.get(month)) for month in MONTHS), 2)
		amounts = [flt(self.amount), *(flt(self.get(month)) for month in MONTHS)]
		if not all(isfinite(amount) and amount >= 0 for amount in amounts) or not self.amount:
			frappe.throw(_("A target must be more than zero, and no month less than zero."))
		same = {"figure": self.figure, "company": self.company or "", "name": ["!=", self.name]}
		same["year_start"] = self.year_start or ["is", "not set"]
		if frappe.db.exists("Cockpit Target", same):
			frappe.throw(_("This figure has a target already."), frappe.DuplicateEntryError)

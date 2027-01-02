from math import isfinite

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class CockpitAlert(Document):
	def validate(self):
		if not (self.off_target or self.direction):
			frappe.throw(_("Choose when you want to be told."))
		if not isfinite(flt(self.amount)):
			frappe.throw(_("The amount is not a number."))
		same = {
			"user": self.user,
			"figure": self.figure,
			"company": self.company or "",
			"name": ["!=", self.name],
		}
		if frappe.db.exists("Cockpit Alert", same):
			frappe.throw(_("You have an alert for this figure already."), frappe.DuplicateEntryError)

import frappe
from frappe import _
from frappe.model.document import Document


class CockpitSettings(Document):
	def validate(self):
		if self.refresh_every and self.refresh_every < 30:
			frappe.throw(_("The dashboards can refresh every 30 seconds at the most."))

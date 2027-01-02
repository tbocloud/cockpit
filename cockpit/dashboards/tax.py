"""GST India, ZATCA (Saudi Arabia) and UAE VAT. Each needs its compliance app."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from cockpit.board import day
from cockpit.dashboards.erpnext import AMBER, BLUE, DONE, GREEN, GREY, PINK, RED, VIOLET

TAXES = ("cgst", "sgst", "igst")
FAILED = ["Failed", "Auto-Retry"]
ANSWERS = {
	"Accepted": GREEN,
	"Accepted with warnings": AMBER,
	"Rejected": RED,
	"Failed": RED,
	"Ready For Batch": VIOLET,
	"Resend": PINK,
	"Submitted": BLUE,
	"Clearance switched off": GREY,
}


def _tax(b, doctype, filters) -> dict | None:
	"""{"2026-01": {"cgst": 1, ...}} of the last 12 months, from the lines of the invoices the reader may see."""
	filters = {**filters, "posting_date": b.last_12_months}
	if b.total(doctype, filters) is None:
		return None
	lines = b.masked(f"{doctype} Item", parent=doctype)
	hidden = b.masked(doctype)
	if hidden & {"posting_date", "company"} or lines.intersection(f"{tax}_amount" for tax in TAXES):
		return None
	allowed = frappe.get_list(
		doctype, filters=b.scope(doctype, filters), pluck="name", order_by=None, limit=0, run=False
	)
	sums = ", ".join(f"sum(line.{tax}_amount) as {tax}" for tax in TAXES)
	query = f"""select doc.company, year(doc.posting_date) as y, month(doc.posting_date) as m, {sums}
		from `tab{doctype} Item` line join `tab{doctype}` doc on doc.name = line.parent
		where line.parent in (select name from ({allowed}) seen) group by doc.company, y, m"""
	rows = b.shared.read(query, lambda: frappe.db.sql(query, as_dict=True), share=not (hidden or lines))
	out = {month: dict.fromkeys(TAXES, 0.0) for month in b.months()}
	for row in rows:
		month = out[f"{cint(row.y)}-{cint(row.m):02d}"]
		for tax in TAXES:
			month[tax] += flt(row[tax]) * (b.rates[row.company] if b.rates else 1)
	return out


def gst(b) -> dict:
	bills = {**DONE, "ineligibility_reason": ["is", "not set"]}
	out, credit = _tax(b, "Sales Invoice", DONE), _tax(b, "Purchase Invoice", bills)
	before, now = b.months(2)
	sold = {m: flt(sum(t.values()), 2) for m, t in (out or {}).items()}
	bought = {m: flt(sum(t.values()), 2) for m, t in (credit or {}).items()}
	month = {**DONE, "posting_date": b.this_month}
	known = out is not None and credit is not None

	def due(m):
		return flt(sold[m] - bought[m], 2)

	kpis, table = [], None
	if out is not None:
		kpis.append(
			b.kpi(
				_("GST on sales this month"),
				"shield",
				"Sales Invoice",
				month,
				value=sold[now],
				fmt="money",
				note=_("{0} last month").format(b.money(sold[before])),
			)
		)
	if credit is not None:
		kpis.append(
			b.kpi(
				_("GST on purchases this month"),
				"shield",
				"Purchase Invoice",
				{**bills, "posting_date": b.this_month},
				value=bought[now],
				fmt="money",
				color=BLUE,
				note=_("{0} last month").format(b.money(bought[before])),
			)
		)
	if known:
		kpis.append(
			{
				"label": _("Difference this month"),
				"icon": "chart",
				"color": VIOLET,
				"fmt": "money",
				"value": due(now),
				"note": _("An estimate. File from GSTR-3B."),
			}
		)
		table = b.table(
			_("Tax by type"),
			[_("Tax"), _("Sales, last month"), _("Purchases"), _("Sales, this month"), _("Purchases")],
			[
				[t.upper(), *(flt(side[m][t], 2) for m in (before, now) for side in (out, credit))]
				for t in TAXES
			],
			"money",
		)
	kpis += [
		b.kpi(
			_("Sales before tax this month"),
			"cash",
			"Sales Invoice",
			month,
			"base_net_total",
			color=GREEN,
			spark="posting_date",
		),
		b.kpi(
			_("e-Invoices pending"),
			"clock",
			"Sales Invoice",
			{**DONE, "einvoice_status": ["in", ["Pending", *FAILED]]},
			color=RED,
			note=_("pending or failed"),
		),
		b.kpi(
			_("e-Waybills pending"),
			"clock",
			"Sales Invoice",
			{**DONE, "e_waybill_status": ["in", ["Pending", *FAILED]]},
			color=AMBER,
			note=_("pending or failed"),
		),
		b.kpi(_("Returns filed"), "doc", "GST Return Log", {"filing_status": "Filed"}, color=PINK),
	]
	missing = b.list("Company", {"gstin": ["is", "not set"], "country": "India"}) or []
	missing = [c.name for c in missing if not b.company or c.name == b.company]
	return {
		"warning": _("No GSTIN is set for {0}.").format(", ".join(missing)) if missing else "",
		"kpis": kpis,
		"trend": b.trend(
			_("GST on sales and purchases · 12 months"),
			[
				out is not None
				and b.series(_("On sales"), "Sales Invoice", "posting_date", DONE, values=sold),
				credit is not None
				and b.series(
					_("On purchases"), "Purchase Invoice", "posting_date", bills, color=AMBER, values=bought
				),
			],
			"money",
		),
		"donut": b.donut(
			_("e-Invoice status · 12 months"),
			"Sales Invoice",
			"einvoice_status",
			{**DONE, "posting_date": b.last_12_months},
			center=_("invoices"),
			colors={
				"": GREY,
				"Not Applicable": GREY,
				"Generated": GREEN,
				"Manually Generated": BLUE,
				"Pending": AMBER,
				"Auto-Retry": VIOLET,
				"Failed": RED,
				"Cancelled": PINK,
			},
		),
		"panels": [
			table,
			b.bars(
				_("Sales by GST category · this month"),
				"Sales Invoice",
				"gst_category",
				month,
				"base_net_total",
			),
			b.bars(
				_("Purchases by GST category · this month"),
				"Purchase Invoice",
				"gst_category",
				{**bills, "posting_date": b.this_month},
				"base_net_total",
			),
			b.rows(
				_("GST returns"),
				"GST Return Log",
				{},
				[
					"return_type",
					"return_period",
					"gstin",
					"filing_date",
					"filing_status",
					"generation_status",
				],
				lambda r: {
					"line1": f"{r.return_type or ''} · {r.return_period or ''}",
					"line2": " · ".join(
						filter(None, (r.gstin, r.filing_date and _("filed {0}").format(day(r.filing_date))))
					),
					"text": _(r.filing_status or r.generation_status or ""),
					"pill": _("action needed") if r.generation_status == "Failed" else "",
				},
				"modified desc",
				empty=_("No return yet."),
			),
		],
	}


def _answers(b, doctype, latest):
	"""Of the invoices that got an answer, how many were accepted."""
	good = {**latest, "integration_status": ["in", ["Accepted", "Accepted with warnings"]]}
	yes, no = b.total(doctype, good) or 0, b.total(doctype, {**latest, "integration_status": "Rejected"}) or 0
	return b.kpi(
		_("Acceptance rate"),
		"target",
		doctype,
		good,
		value=flt(yes * 100 / (yes + no), 1) if yes + no else 0,
		fmt="pct",
		note=_("{0} of {1} answered").format(yes, yes + no),
	)


def _latest(b, title, doctype, filters):
	return b.rows(
		title,
		doctype,
		filters,
		["sales_invoice", "invoice_doctype", "last_attempt", "integration_status"],
		lambda r: {
			"line1": r.sales_invoice or r.name,
			"line2": " · ".join(
				filter(None, (_(r.invoice_doctype or ""), r.last_attempt and day(r.last_attempt.date())))
			),
			"text": _(r.integration_status or ""),
			"pill": _("action needed") if r.integration_status in ("Rejected", "Failed") else "",
		},
		"creation desc",
		7,
		_("Nothing was sent yet."),
	)


def zatca(b) -> dict:
	sent, latest = "Sales Invoice Additional Fields", {"is_latest": 1}

	def kpi(label, icon, status, color):
		return b.kpi(label, icon, sent, {**latest, "integration_status": status}, color=color)

	return {
		"kpis": [
			b.kpi(_("Invoices for ZATCA"), "shield", sent, latest, spark="creation"),
			kpi(_("Accepted"), "check", "Accepted", GREEN),
			kpi(_("Accepted with warnings"), "alert", "Accepted with warnings", AMBER),
			kpi(_("Rejected"), "alert", "Rejected", RED),
			kpi(_("Waiting to be sent"), "clock", ["in", ["Ready For Batch", "Resend"]], VIOLET),
			_answers(b, sent, latest),
		],
		"trend": b.trend(
			_("Invoices and submissions · 12 months"),
			[
				b.series(_("Sales invoices"), "Sales Invoice", "posting_date", DONE, bars=True),
				b.series(_("For ZATCA"), sent, "creation", latest, color=GREEN, bars=True),
			],
		),
		"donut": b.donut(
			_("Clearance status"), sent, "integration_status", latest, center=_("invoices"), colors=ANSWERS
		),
		"panels": [
			b.bars(_("Integration log by status"), "ZATCA Integration Log", "status"),
			_latest(b, _("Latest submissions"), sent, latest),
		],
	}


def uae_vat(b) -> dict:
	sent, came, latest = (
		"UAE Sales Invoice Additional Fields",
		"UAE Incoming E-Invoice",
		{"is_latest": 1},
	)
	tax = "base_total_taxes_and_charges"

	def kpi(label, icon, status, color):
		return b.kpi(label, icon, sent, {**latest, "integration_status": ["in", status]}, color=color)

	return {
		"kpis": [
			b.kpi(
				_("Output VAT"),
				"shield",
				"Sales Invoice",
				DONE,
				tax,
				spark="posting_date",
				date="posting_date",
				key="tax_on_sales",
			),
			b.kpi(
				_("Input VAT"),
				"shield",
				"Purchase Invoice",
				DONE,
				tax,
				color=BLUE,
				spark="posting_date",
				date="posting_date",
				key="tax_on_purchases",
			),
			kpi(_("E-invoices accepted"), "check", ["Accepted", "Accepted with warnings"], GREEN),
			kpi(_("Rejected or failed"), "alert", ["Rejected", "Failed"], RED),
			kpi(_("Waiting"), "clock", ["Ready For Batch", "Resend", "Submitted"], AMBER),
			b.kpi(
				_("Incoming to review"),
				"doc",
				came,
				{"status": ["in", ["Received", "Needs Review", "Error"]]},
				color=VIOLET,
				now=True,
				key="incoming_to_review",
			),
		],
		"trend": b.trend(
			_("Output and input VAT · 12 months"),
			[
				b.series(_("Output VAT"), "Sales Invoice", "posting_date", DONE, tax),
				b.series(_("Input VAT"), "Purchase Invoice", "posting_date", DONE, tax, AMBER),
			],
			"money",
		),
		"donut": b.donut(
			_("E-invoice status"), sent, "integration_status", latest, center=_("e-invoices"), colors=ANSWERS
		),
		"panels": [
			b.bars(_("Incoming e-invoices by status"), came, "status"),
			_latest(b, _("Latest submissions"), sent, latest),
		],
	}

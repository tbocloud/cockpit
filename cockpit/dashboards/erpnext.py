from frappe import _
from frappe.utils import add_days, flt, getdate

from cockpit.board import NotHere, between, day, days_late

# the colours of the desk, which follow its theme
VIOLET, GREEN, AMBER, RED, BLUE, PINK, TEAL, CYAN, PURPLE, GREY = (
	f"var(--{name}-500)"
	for name in ("violet", "green", "amber", "red", "blue", "pink", "teal", "cyan", "purple", "gray")
)
DONE = {"docstatus": 1}
RECEIVED = {**DONE, "payment_type": "Receive"}
PAID = {**DONE, "payment_type": "Pay"}
UNPAID = {"docstatus": 1, "outstanding_amount": [">", 0]}
LEAD_COLORS = {
	"Lead": BLUE,
	"Open": CYAN,
	"Replied": VIOLET,
	"Interested": PURPLE,
	"Opportunity": TEAL,
	"Quotation": PINK,
	"Lost Quotation": RED,
	"Converted": GREEN,
	"Do Not Contact": GREY,
}


def overdue(b) -> dict:
	return {**UNPAID, "due_date": ["<", b.today]}


def many(b, text, doctype, filters) -> str:
	"""`text` with the count in it, empty when the reader may not know."""
	n = b.total(doctype, filters)
	return "" if n is None else text.format(f"{n:,}")


def bills(b, title, doctype, party, filters, empty):
	"""Unpaid invoices, the largest first."""
	name = f"{party}_name"
	return b.rows(
		title,
		doctype,
		filters,
		[name, "due_date", "outstanding_amount"],
		lambda r: {
			"line1": r[name],
			"line2": f"{r.name} · {_('due {0}').format(day(r.due_date))}",
			"value": r.outstanding_amount,
			"pill": days_late(r.due_date, b.today),
		},
		"outstanding_amount desc, due_date",
		empty=empty,
	)


def revenue(b, label, **more):
	return b.kpi(
		label,
		"cash",
		"Sales Invoice",
		DONE,
		"base_net_total",
		spark="posting_date",
		date="posting_date",
		good="up",
		**more,
		key="revenue",
		why=("customer", "item", "branch"),
	)


def spend(b, label, **more):
	return b.kpi(
		label,
		"doc",
		"Purchase Invoice",
		DONE,
		"base_net_total",
		color=AMBER,
		spark="posting_date",
		date="posting_date",
		**more,
		key="spend",
		why=("supplier", "item", "branch"),
	)


def collected(b):
	return b.kpi(
		_("Cash collected"),
		"bolt",
		"Payment Entry",
		RECEIVED,
		"base_received_amount",
		color=GREEN,
		spark="posting_date",
		date="posting_date",
		good="up",
		key="cash_collected",
		why=("party", "mode_of_payment", "branch"),
	)


def late_receivables(b):
	return b.kpi(
		_("Overdue receivables"),
		"clock",
		"Sales Invoice",
		overdue(b),
		"outstanding_amount",
		color=RED,
		now=True,
		good="down",
		key="overdue_receivables",
	)


def executive(b) -> dict:
	period = {**DONE, "posting_date": b.period}
	quotes = {**DONE, "status": "Open"}
	return {
		"kpis": [
			revenue(b, _("Revenue")),
			collected(b),
			b.kpi(
				_("Receivables"),
				"alert",
				"Sales Invoice",
				UNPAID,
				"outstanding_amount",
				color=RED,
				note=many(b, _("{0} overdue invoices"), "Sales Invoice", overdue(b)),
				now=True,
				key="receivables",
			),
			b.kpi(
				_("Payables"),
				"doc",
				"Purchase Invoice",
				UNPAID,
				"outstanding_amount",
				color=AMBER,
				note=many(b, _("{0} bills unpaid"), "Purchase Invoice", UNPAID),
				now=True,
				key="payables",
			),
			b.kpi(
				_("Open quotations"),
				"target",
				"Quotation",
				quotes,
				"base_grand_total",
				color=VIOLET,
				note=many(b, _("{0} quotes awaiting decision"), "Quotation", quotes),
				now=True,
				key="open_quotations",
			),
			b.kpi(
				_("New leads"),
				"users",
				"Lead",
				color=BLUE,
				spark="creation",
				date="creation",
				good="up",
				key="new_leads",
				why=("utm_source", "lead_owner"),
			),
			b.kpi(
				_("Active employees"),
				"users",
				"Employee",
				{"status": "Active"},
				color=TEAL,
				now=True,
				key="active_employees",
			),
		],
		"trend": b.trend(
			_("Revenue, cash collected and purchases · 12 months"),
			[
				b.series(_("Revenue"), "Sales Invoice", "posting_date", DONE, "base_net_total"),
				b.series(
					_("Collected"),
					"Payment Entry",
					"posting_date",
					RECEIVED,
					"base_received_amount",
					GREEN,
				),
				b.series(_("Purchases"), "Purchase Invoice", "posting_date", DONE, "base_net_total", AMBER),
			],
			"money",
		),
		"donut": b.donut(_("Lead funnel"), "Lead", "status", center=_("leads"), colors=LEAD_COLORS),
		"panels": [
			b.bars(
				_("Top customers · revenue in the period"),
				"Sales Invoice",
				"customer",
				period,
				"base_net_total",
				7,
			),
			bills(
				b,
				_("Needs attention · largest overdue"),
				"Sales Invoice",
				"customer",
				overdue(b),
				_("Nobody is late."),
			),
		],
	}


def finance(b) -> dict:
	period = {**DONE, "posting_date": b.period}
	old = {**UNPAID, "due_date": ["<", add_days(b.today, -90)]}
	journals = {**DONE, "posting_date": b.last_12_months}
	tax = "base_total_taxes_and_charges"
	late = b.total("Sales Invoice", old, "outstanding_amount")
	return {
		"kpis": [
			revenue(b, _("Revenue")),
			spend(b, _("Spend")),
			b.kpi(
				_("Receivables"),
				"alert",
				"Sales Invoice",
				UNPAID,
				"outstanding_amount",
				color=RED,
				note=_("{0} over 90 days").format(b.money(late)) if late is not None else "",
				now=True,
				key="receivables",
			),
			late_receivables(b),
			b.kpi(
				_("Payables"),
				"clock",
				"Purchase Invoice",
				UNPAID,
				"outstanding_amount",
				color=VIOLET,
				now=True,
				key="payables",
			),
			b.kpi(
				_("Tax on sales"),
				"shield",
				"Sales Invoice",
				DONE,
				tax,
				color=GREEN,
				date="posting_date",
				key="tax_on_sales",
			),
			b.kpi(
				_("Tax on purchases"),
				"shield",
				"Purchase Invoice",
				DONE,
				tax,
				color=BLUE,
				date="posting_date",
				key="tax_on_purchases",
			),
			b.kpi(
				_("Invoices not submitted"),
				"edit",
				"Sales Invoice",
				{"docstatus": 0},
				color=PINK,
				note=many(b, _("{0} supplier bills"), "Purchase Invoice", {"docstatus": 0}),
				now=True,
				key="draft_invoices",
			),
		],
		"trend": b.trend(
			_("Revenue and spend · 12 months"),
			[
				b.series(_("Revenue"), "Sales Invoice", "posting_date", DONE, "base_net_total"),
				b.series(_("Spend"), "Purchase Invoice", "posting_date", DONE, "base_net_total", AMBER),
			],
			"money",
		),
		"donut": ageing(b, _("Receivables by age"), "Sales Invoice"),
		"panels": [
			b.bars(_("Receivables by customer"), "Sales Invoice", "customer", UNPAID, "outstanding_amount"),
			b.by_branch(_("Revenue by branch · in the period"), "Sales Invoice", period, "base_net_total"),
			b.by_branch(_("Receivables by branch"), "Sales Invoice", UNPAID, "outstanding_amount"),
			b.rows(
				_("Latest journal entries"),
				"Journal Entry",
				journals,
				["title", "voucher_type", "posting_date", "total_debit"],
				lambda r: {
					"line1": r.title or r.name,
					"line2": f"{_(r.voucher_type)} · {day(r.posting_date)}",
					"value": r.total_debit,
				},
				"posting_date desc, creation desc",
			),
		],
	}


def ageing(b, title, doctype):
	def due(start, end):
		return {**UNPAID, "due_date": between(add_days(b.today, -end), add_days(b.today, -start))}

	return b.slices(
		title,
		doctype,
		[
			(_("Not due"), {**UNPAID, "due_date": [">=", b.today]}, GREEN),
			(_("1-30 days"), due(1, 30), CYAN),
			(_("31-60 days"), due(31, 60), AMBER),
			(_("61-90 days"), due(61, 90), PINK),
			(_("Over 90 days"), {**UNPAID, "due_date": ["<", add_days(b.today, -90)]}, RED),
		],
		"outstanding_amount",
		_("outstanding"),
	)


def cash(b) -> dict:
	came = {**RECEIVED, "posting_date": b.last_12_months}
	went = {**PAID, "posting_date": b.last_12_months}
	both = {**DONE, "payment_type": ["in", ["Receive", "Pay"]]}
	period = {**RECEIVED, "posting_date": b.period}

	def net(dates):
		inside = b.total("Payment Entry", {**RECEIVED, "posting_date": dates}, "base_received_amount")
		out = b.total("Payment Entry", {**PAID, "posting_date": dates}, "base_paid_amount")
		if None in (inside, out):
			raise NotHere("one half of the cash flow")
		return flt(inside - out, 2)

	return {
		"kpis": [
			b.kpi(
				_("Received today"),
				"bolt",
				"Payment Entry",
				{**RECEIVED, "posting_date": b.today},
				"base_received_amount",
				color=TEAL,
			),
			collected(b),
			b.kpi(
				_("Paid out"),
				"cash",
				"Payment Entry",
				PAID,
				"base_paid_amount",
				color=RED,
				spark="posting_date",
				date="posting_date",
				key="paid_out",
				why=("party", "mode_of_payment", "branch"),
			),
			b.kpi(
				_("Net cash flow"),
				"chart",
				"Payment Entry",
				both,
				value=net,
				fmt="money",
				date="posting_date",
				good="up",
				key="net_cash_flow",
			),
			b.kpi(
				_("Payments not submitted"),
				"clock",
				"Payment Entry",
				{"docstatus": 0},
				color=AMBER,
				now=True,
				key="draft_payments",
			),
			b.kpi(
				_("Payments recorded"),
				"doc",
				"Payment Entry",
				both,
				color=VIOLET,
				date="posting_date",
				key="payments",
				why=("party", "mode_of_payment", "branch"),
			),
		],
		"trend": b.trend(
			_("Cash in and cash out · 12 months"),
			[
				b.series(
					_("In"),
					"Payment Entry",
					"posting_date",
					RECEIVED,
					"base_received_amount",
					GREEN,
					bars=True,
				),
				b.series(
					_("Out"),
					"Payment Entry",
					"posting_date",
					PAID,
					"base_paid_amount",
					RED,
					bars=True,
				),
			],
			"money",
		),
		"donut": b.donut(
			_("Received by mode · in the period"),
			"Payment Entry",
			"mode_of_payment",
			period,
			"base_received_amount",
			_("received"),
		),
		"panels": [
			b.bars(
				_("Received from · 12 months"),
				"Payment Entry",
				"party",
				came,
				"base_received_amount",
				label="party_name",
			),
			b.bars(
				_("Paid to · 12 months"),
				"Payment Entry",
				"party",
				went,
				"base_paid_amount",
				label="party_name",
			),
			b.by_branch(
				_("Received by branch · in the period"), "Payment Entry", period, "base_received_amount"
			),
			b.rows(
				_("Latest payments"),
				"Payment Entry",
				{**both, "posting_date": b.last_12_months},
				[
					"party_name",
					"payment_type",
					"mode_of_payment",
					"posting_date",
					"base_received_amount",
					"base_paid_amount",
				],
				lambda r: {
					"line1": r.party_name or r.name,
					"line2": " · ".join(
						filter(None, (_(r.payment_type), r.mode_of_payment, day(r.posting_date)))
					),
					"value": r.base_received_amount if r.payment_type == "Receive" else -r.base_paid_amount,
				},
				"posting_date desc, creation desc",
				7,
			),
		],
	}


def sales(b) -> dict:
	period = {**DONE, "posting_date": b.period}
	quotes = {**DONE, "status": "Open"}
	won = {**DONE, "status": ["in", ["Ordered", "Partially Ordered"]]}
	ended = {**DONE, "status": ["in", ["Ordered", "Partially Ordered", "Lost", "Expired"]]}
	n_won, n_ended = (
		b.total("Quotation", {**which, "transaction_date": b.period}) or 0 for which in (won, ended)
	)
	return {
		"kpis": [
			revenue(b, _("Invoiced")),
			b.kpi(
				_("Open quotations"),
				"doc",
				"Quotation",
				quotes,
				"base_grand_total",
				color=VIOLET,
				note=many(b, _("{0} quotations open"), "Quotation", quotes),
				now=True,
				key="open_quotations",
			),
			b.kpi(
				_("Orders"),
				"box",
				"Sales Order",
				DONE,
				"base_grand_total",
				color=BLUE,
				spark="transaction_date",
				date="transaction_date",
				good="up",
				key="orders",
				why=("customer", "item", "branch"),
			),
			b.kpi(
				_("Receivables"),
				"alert",
				"Sales Invoice",
				UNPAID,
				"outstanding_amount",
				color=RED,
				note=many(b, _("{0} invoices overdue"), "Sales Invoice", overdue(b)),
				now=True,
				key="receivables",
			),
			late_receivables(b),
			b.kpi(
				_("Quote win rate"),
				"target",
				"Quotation",
				won,
				value=lambda _dates: flt(n_won * 100 / n_ended, 1) if n_ended else None,
				fmt="pct",
				color=GREEN,
				note=_("{0} of {1} decided").format(n_won, n_ended),
				date="transaction_date",
				compare=False,
				key="quote_win_rate",
			),
		],
		"trend": b.trend(
			_("Invoiced and quoted · 12 months"),
			[
				b.series(_("Invoiced"), "Sales Invoice", "posting_date", DONE, "base_net_total"),
				b.series(_("Quoted"), "Quotation", "transaction_date", DONE, "base_grand_total", VIOLET),
			],
			"money",
		),
		"donut": b.donut(
			_("Quotations · 12 months"),
			"Quotation",
			"status",
			{"docstatus": ["<", 2], "transaction_date": b.last_12_months},
			center=_("quotes"),
			colors={"Open": CYAN, "Ordered": GREEN, "Expired": AMBER, "Lost": RED, "Draft": GREY},
		),
		"panels": [
			b.bars(
				_("Top customers · invoiced in the period"),
				"Sales Invoice",
				"customer",
				period,
				"base_net_total",
			),
			b.by_branch(_("Invoiced by branch · in the period"), "Sales Invoice", period, "base_net_total"),
			bills(
				b,
				_("Overdue invoices · largest first"),
				"Sales Invoice",
				"customer",
				overdue(b),
				_("Nobody is late."),
			),
		],
	}


def crm(b) -> dict:
	far = {"status": ["in", ["Opportunity", "Quotation", "Converted"]]}
	everyone, reached = b.total("Lead"), b.total("Lead", far)
	return {
		"kpis": [
			b.kpi(
				_("Total leads"),
				"users",
				"Lead",
				note=many(
					b,
					_("{0} still in play"),
					"Lead",
					{"status": ["not in", ["Do Not Contact", "Converted", "Lost Quotation"]]},
				),
			),
			b.kpi(
				_("New leads"),
				"bolt",
				"Lead",
				color=BLUE,
				spark="creation",
				date="creation",
				good="up",
				key="new_leads",
				why=("utm_source", "lead_owner"),
			),
			b.kpi(
				_("Not answered yet"),
				"clock",
				"Lead",
				{"status": ["in", ["Lead", "Open"]]},
				color=AMBER,
				note=_("status Lead or Open"),
				now=True,
				key="leads_not_answered",
			),
			b.kpi(
				_("Reached a quote"),
				"target",
				"Lead",
				far,
				value=flt(reached * 100 / everyone, 1) if everyone else 0,
				fmt="pct",
				color=GREEN,
				note=_("{0} of {1} leads").format(reached or 0, everyone or 0),
			),
			b.kpi(
				_("Open opportunities"),
				"chart",
				"Opportunity",
				{"status": "Open"},
				color=VIOLET,
				note=b.money(b.total("Opportunity", {"status": "Open"}, "base_opportunity_amount")),
				now=True,
				key="open_opportunities",
			),
		],
		"trend": b.trend(
			_("Leads · 12 months"),
			[
				b.series(_("New leads"), "Lead", "creation"),
				b.series(_("Reached a quote"), "Lead", "creation", far, color=GREEN),
			],
		),
		"donut": b.donut(_("Lead status"), "Lead", "status", center=_("leads"), colors=LEAD_COLORS),
		"panels": [
			b.bars(_("Lead sources"), "Lead", "utm_source"),
			b.bars(_("Leads by owner"), "Lead", "lead_owner"),
			b.rows(
				_("Latest leads"),
				"Lead",
				{},
				["lead_name", "company_name", "utm_source", "creation", "status"],
				lambda r: {
					"line1": r.company_name or r.lead_name or r.name,
					"line2": " · ".join(filter(None, (r.utm_source, day(getdate(r.creation))))),
					"text": _(r.status),
				},
				"creation desc",
				7,
			),
		],
	}


def procurement(b) -> dict:
	waiting = {"docstatus": ["<", 2], "status": ["in", ["Draft", "Pending", "Partially Ordered"]]}
	receive = {**DONE, "status": ["in", ["To Receive and Bill", "To Receive"]]}
	return {
		"kpis": [
			b.kpi(
				_("Ordered"),
				"box",
				"Purchase Order",
				DONE,
				"base_grand_total",
				spark="transaction_date",
				date="transaction_date",
				key="ordered",
				why=("supplier", "item", "branch"),
			),
			spend(b, _("Billed")),
			b.kpi(
				_("Orders to receive"),
				"clock",
				"Purchase Order",
				receive,
				color=AMBER,
				now=True,
				key="orders_to_receive",
			),
			b.kpi(
				_("Orders to bill"),
				"doc",
				"Purchase Order",
				{**DONE, "status": "To Bill"},
				color=VIOLET,
				now=True,
				key="orders_to_bill",
			),
			b.kpi(
				_("Payables"),
				"alert",
				"Purchase Invoice",
				UNPAID,
				"outstanding_amount",
				color=RED,
				note=many(b, _("{0} bills overdue"), "Purchase Invoice", overdue(b)),
				now=True,
				key="payables",
			),
			b.kpi(
				_("Material requests open"),
				"bolt",
				"Material Request",
				waiting,
				color=BLUE,
				now=True,
				key="open_material_requests",
			),
			b.kpi(
				_("Active suppliers"),
				"users",
				"Supplier",
				{"disabled": 0},
				color=GREEN,
				now=True,
				key="active_suppliers",
			),
		],
		"trend": b.trend(
			_("Purchase orders and supplier bills · 12 months"),
			[
				b.series(
					_("Ordered"),
					"Purchase Order",
					"transaction_date",
					DONE,
					"base_grand_total",
					VIOLET,
					bars=True,
				),
				b.series(_("Billed"), "Purchase Invoice", "posting_date", DONE, "base_net_total", bars=True),
			],
			"money",
		),
		"donut": ageing(b, _("Payables by age"), "Purchase Invoice"),
		"panels": [
			b.bars(_("Payables by supplier"), "Purchase Invoice", "supplier", UNPAID, "outstanding_amount"),
			b.bars(_("Purchase order status"), "Purchase Order", "status", {"docstatus": ["<", 2]}),
			b.by_branch(
				_("Billed by branch · in the period"),
				"Purchase Invoice",
				{**DONE, "posting_date": b.period},
				"base_net_total",
			),
			bills(
				b,
				_("Supplier bills to pay"),
				"Purchase Invoice",
				"supplier",
				UNPAID,
				_("No bill is waiting."),
			),
		],
	}


def stock(b) -> dict:
	in_stock = {"actual_qty": [">", 0]}
	period = {**DONE, "posting_date": b.period}
	return {
		"kpis": [
			b.kpi(
				_("Stock value"),
				"cash",
				"Bin",
				{},
				"stock_value",
				note=many(b, _("{0} items and warehouses with stock"), "Bin", in_stock),
				now=True,
				key="stock_value",
			),
			b.kpi(
				_("Active items"),
				"box",
				"Item",
				{"disabled": 0},
				color=VIOLET,
				note=many(b, _("{0} stock items"), "Item", {"disabled": 0, "is_stock_item": 1}),
				now=True,
				key="active_items",
			),
			b.kpi(
				_("Running short"),
				"alert",
				"Bin",
				{"projected_qty": ["<", 0]},
				color=RED,
				note=_("projected quantity below 0"),
				now=True,
				key="items_running_short",
			),
			b.kpi(
				_("Delivered"),
				"bolt",
				"Delivery Note",
				DONE,
				"base_grand_total",
				color=GREEN,
				note=many(b, _("{0} delivery notes"), "Delivery Note", period),
				date="posting_date",
				good="up",
				key="delivered",
				why=("customer", "item", "branch"),
			),
			b.kpi(
				_("Received"),
				"doc",
				"Purchase Receipt",
				DONE,
				"base_grand_total",
				color=AMBER,
				note=many(b, _("{0} receipts"), "Purchase Receipt", period),
				date="posting_date",
				key="goods_received",
				why=("supplier", "item", "branch"),
			),
		],
		"trend": b.trend(
			_("Goods out and goods in · 12 months"),
			[
				b.series(
					_("Delivered"),
					"Delivery Note",
					"posting_date",
					DONE,
					"base_grand_total",
					GREEN,
					bars=True,
				),
				b.series(
					_("Received"),
					"Purchase Receipt",
					"posting_date",
					DONE,
					"base_grand_total",
					AMBER,
					bars=True,
				),
			],
			"money",
		),
		"donut": b.donut(_("Items by group"), "Item", "item_group", {"disabled": 0}, center=_("items")),
		"panels": [
			b.bars(_("Stock value by warehouse"), "Bin", "warehouse", {}, "stock_value"),
			b.rows(
				_("Highest stock value"),
				"Bin",
				{"stock_value": [">", 0]},
				["item_code", "warehouse", "actual_qty", "stock_value"],
				lambda r: {
					"line1": r.item_code,
					"line2": f"{r.warehouse} · {_('quantity {0}').format(f'{flt(r.actual_qty):g}')}",
					"value": r.stock_value,
				},
				"stock_value desc",
			),
		],
	}


def manufacturing(b) -> dict:
	going = {"docstatus": 1, "status": ["in", ["Not Started", "In Process"]]}
	planned = {"docstatus": 1}
	return {
		"kpis": [
			b.kpi(_("Work orders open"), "bolt", "Work Order", going),
			b.kpi(
				_("Past their end date"),
				"alert",
				"Work Order",
				{**going, "planned_end_date": ["<", b.today]},
				color=RED,
			),
			b.kpi(
				_("Completed"), "check", "Work Order", {"docstatus": 1, "status": "Completed"}, color=GREEN
			),
			b.kpi(
				_("Units produced"),
				"box",
				"Work Order",
				planned,
				"produced_qty",
				color=VIOLET,
				spark="planned_start_date",
			),
			b.kpi(
				_("Active bills of materials"),
				"doc",
				"BOM",
				{"docstatus": 1, "is_active": 1},
				color=AMBER,
			),
		],
		"trend": b.trend(
			_("Planned and produced · 12 months"),
			[
				b.series(_("Planned"), "Work Order", "planned_start_date", planned, "qty", VIOLET, bars=True),
				b.series(
					_("Produced"),
					"Work Order",
					"planned_start_date",
					planned,
					"produced_qty",
					GREEN,
					bars=True,
				),
			],
		),
		"donut": b.donut(
			_("Work order status"), "Work Order", "status", {"docstatus": ["<", 2]}, center=_("orders")
		),
		"panels": [
			b.bars(_("Most produced items"), "Work Order", "production_item", planned, "produced_qty"),
			b.rows(
				_("Open work orders"),
				"Work Order",
				going,
				["production_item", "item_name", "planned_start_date", "produced_qty", "qty"],
				lambda r: {
					"line1": r.item_name or r.production_item,
					"line2": f"{r.name} · {day(getdate(r.planned_start_date))}",
					"text": f"{flt(r.produced_qty):g} / {flt(r.qty):g}",
				},
				"planned_start_date",
				empty=_("No work order is open."),
			),
		],
	}


def quality(b) -> dict:
	live = {"docstatus": ["<", 2]}
	return {
		"kpis": [
			b.kpi(_("Inspections"), "shield", "Quality Inspection", live, spark="report_date"),
			b.kpi(_("Accepted"), "check", "Quality Inspection", {**live, "status": "Accepted"}, color=GREEN),
			b.kpi(_("Rejected"), "alert", "Quality Inspection", {**live, "status": "Rejected"}, color=RED),
			b.kpi(_("Open non-conformances"), "alert", "Non Conformance", {"status": "Open"}, color=AMBER),
			b.kpi(_("Open actions"), "bolt", "Quality Action", {"status": "Open"}, color=VIOLET),
		],
		"trend": b.trend(
			_("Inspections · 12 months"),
			[
				b.series(
					_("Accepted"),
					"Quality Inspection",
					"report_date",
					{**live, "status": "Accepted"},
					color=GREEN,
					bars=True,
				),
				b.series(
					_("Rejected"),
					"Quality Inspection",
					"report_date",
					{**live, "status": "Rejected"},
					color=RED,
					bars=True,
				),
			],
		),
		"donut": b.donut(
			_("Results"),
			"Quality Inspection",
			"status",
			live,
			center=_("inspections"),
			colors={"Accepted": GREEN, "Rejected": RED, "Cancelled": GREY},
		),
		"panels": [
			b.bars(_("By type of inspection"), "Quality Inspection", "inspection_type", live),
			b.rows(
				_("Latest inspections"),
				"Quality Inspection",
				live,
				["item_code", "inspection_type", "report_date", "status"],
				lambda r: {
					"line1": r.item_code or r.name,
					"line2": f"{_(r.inspection_type)} · {day(r.report_date)}",
					"text": _(r.status or ""),
				},
				"report_date desc, creation desc",
				empty=_("No inspection yet."),
			),
		],
	}


def projects(b) -> dict:
	going = {"status": "Open"}
	todo = {"status": ["in", ["Open", "Working", "Pending Review", "Overdue"]]}
	hours = {"docstatus": ["<", 2]}
	found = b.list("Project", going, ["name", "project_name", "percent_complete"], "percent_complete desc")
	return {
		"kpis": [
			b.kpi(_("Open projects"), "box", "Project", going, now=True, key="open_projects"),
			b.kpi(
				_("Average completion"),
				"target",
				"Project",
				going,
				"percent_complete",
				"AVG",
				color=GREEN,
				fmt="pct",
				note=_("of the open projects"),
				now=True,
				key="project_completion",
			),
			b.kpi(_("Open tasks"), "check", "Task", todo, color=VIOLET, now=True, key="open_tasks"),
			b.kpi(
				_("Overdue tasks"),
				"alert",
				"Task",
				{**todo, "exp_end_date": ["<", b.today]},
				color=RED,
				now=True,
				key="overdue_tasks",
			),
			b.kpi(
				_("Hours logged"),
				"clock",
				"Timesheet",
				hours,
				"total_hours",
				color=AMBER,
				fmt="hours",
				spark="start_date",
				date="start_date",
				key="hours_logged",
			),
		],
		"trend": b.trend(
			_("Hours logged · 12 months"),
			[
				b.series(
					_("Hours"),
					"Timesheet",
					"start_date",
					{"docstatus": ["<", 2]},
					"total_hours",
					AMBER,
					bars=True,
				)
			],
			"hours",
		),
		"donut": b.donut(
			_("Tasks by status"), "Task", "status", {"status": ["!=", "Template"]}, center=_("tasks")
		),
		"panels": [
			b.ranking(
				_("Project completion"),
				[
					{
						"label": p.project_name,
						"value": flt(p.percent_complete, 1),
						"route": {"form": ["Project", p.name]},
					}
					for p in found[:8]
				],
				"pct",
				count=len(found),
				empty=_("No project is open."),
			)
			if found is not None
			else None,
			b.rows(
				_("Next deadlines"),
				"Project",
				{**going, "expected_end_date": ["is", "set"]},
				["project_name", "customer", "expected_end_date", "percent_complete"],
				lambda r: {
					"line1": r.project_name,
					"line2": f"{r.customer or _('Internal')} · {_('ends {0}').format(day(r.expected_end_date))}",
					"text": f"{flt(r.percent_complete):.0f}%",
					"pill": days_late(r.expected_end_date, b.today),
				},
				"expected_end_date",
				empty=_("No open project has an end date."),
			),
		],
	}


def support(b) -> dict:
	waiting = {"status": ["in", ["Open", "Replied", "On Hold"]]}
	return {
		"kpis": [
			b.kpi(_("Open issues"), "alert", "Issue", waiting, color=RED, now=True, key="open_issues"),
			b.kpi(
				_("Issues opened"),
				"bolt",
				"Issue",
				spark="opening_date",
				date="opening_date",
				good="down",
				key="issues_opened",
				why=("customer",),
			),
			b.kpi(
				_("Resolved or closed"),
				"check",
				"Issue",
				{"status": ["in", ["Resolved", "Closed"]]},
				color=GREEN,
			),
			b.kpi(
				_("High priority open"),
				"target",
				"Issue",
				{**waiting, "priority": "High"},
				color=AMBER,
				now=True,
				key="urgent_issues",
			),
		],
		"trend": b.trend(
			_("Issues opened · 12 months"),
			[b.series(_("Issues"), "Issue", "opening_date", color=RED, bars=True)],
		),
		"donut": b.donut(_("Issue status"), "Issue", "status", center=_("issues")),
		"panels": [
			b.bars(_("Issues by customer"), "Issue", "customer"),
			b.rows(
				_("Waiting the longest"),
				"Issue",
				waiting,
				["subject", "customer", "raised_by", "opening_date", "priority"],
				lambda r: {
					"line1": r.subject,
					"line2": " · ".join(filter(None, (r.customer or r.raised_by, day(r.opening_date)))),
					"text": r.priority or "",
				},
				"opening_date, creation",
				empty=_("No issue is open."),
			),
		],
	}


def assets(b) -> dict:
	owned = {"docstatus": 1, "status": ["not in", ["Sold", "Scrapped", "Capitalized"]]}
	return {
		"kpis": [
			b.kpi(_("Assets"), "box", "Asset", owned),
			b.kpi(_("Purchase value"), "cash", "Asset", owned, "net_purchase_amount", color=VIOLET),
			b.kpi(_("Current book value"), "chart", "Asset", owned, "value_after_depreciation", color=GREEN),
			b.kpi(
				_("In maintenance"),
				"alert",
				"Asset",
				{"docstatus": 1, "status": ["in", ["In Maintenance", "Out of Order"]]},
				color=RED,
			),
			b.kpi(_("In draft"), "clock", "Asset", {"docstatus": 0}, color=AMBER),
		],
		"trend": b.trend(
			_("Assets bought · 24 months"),
			[
				b.series(
					_("Purchase value"),
					"Asset",
					"purchase_date",
					{"docstatus": 1},
					"net_purchase_amount",
					VIOLET,
					bars=True,
					n=24,
				)
			],
			"money",
			24,
		),
		"donut": b.donut(_("Assets by category"), "Asset", "asset_category", owned, center=_("assets")),
		"panels": [
			b.bars(_("Value by location"), "Asset", "location", owned, "net_purchase_amount"),
			b.rows(
				_("Recently added"),
				"Asset",
				{"docstatus": ["<", 2]},
				["asset_name", "asset_category", "location", "net_purchase_amount"],
				lambda r: {
					"line1": r.asset_name,
					"line2": " · ".join(filter(None, (r.asset_category, r.location))),
					"value": r.net_purchase_amount,
				},
				"creation desc",
				empty=_("No asset yet."),
			),
		],
	}

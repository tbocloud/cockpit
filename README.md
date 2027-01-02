### Cockpit

One dashboard design for the workspaces of ERPNext, HRMS, Education and the compliance apps (GST India, ZATCA, UAE VAT).

Install it and the dashboards are there: each stands at the top of its workspace. No workspace of another app is
changed, and uninstalling leaves nothing behind. A dashboard comes only when its documents exist on the site, so a
site without HRMS has no HR dashboards, one without Education has no school dashboard, and GST needs India Compliance.

- The figures are added up in the database and follow the permissions of the reader.
- A click on a figure opens exactly the records it counts.
- A figure, group or list that shows a field masked for the reader is left out.
- The dashboards refresh every minute, and rest while they are off screen. What was just added up is shared for that
  minute with every reader who may see the same records, so many open dashboards cost about as much as one. "Updated"
  is the time of the oldest figure; "Refresh now" reads everything afresh.
- One selector for the period: this month, quarter or financial year, or the last whole one. The figures that follow it
  are compared with the same days last year, or with the period before, and say whether that is better or worse.
  Figures such as receivables are as of today and are not compared.
- A figure can have a target: at least, or at most. The tile says how much of it is reached and whether that is on pace.
  The target button on a tile is there for the role **Cockpit Target Manager** and for System Managers. Figures over a
  period have twelve monthly amounts for a financial year, others one amount. Only a reader who sees all documents of
  the company sees its target. "All companies" adds the targets up when every company has one, but
  not rates and averages.
- "Why?" on a compared figure names the customers, suppliers, items, branches and so on that moved it the most. It is plain
  addition: the parts always add up to the change, and each opens its records.
- The bell on a tile sets an alert for yourself: when this month is 10% or more off the pace of its target, or by an
  amount of your own. Every morning at 7:00, in the time zone of the site, each alert is checked with the permissions of
  the person who set it. You are told once, in the bell of the desk and if you like in one e-mail a day, and not again
  while it stays so. "Behind" is not said before the 8th of a month, and whether a month stayed below an amount is known
  on the 3rd of the next. It needs the scheduler, and for mails an outgoing e-mail account. Your alerts are in the list
  **Cockpit Alert**; System Managers can see and remove those of others.
- The look is the desk's own, in light and dark, with the colours of the site's skin.
- With several companies there is a company selector. "All companies" converts to one currency at today's rate, and
  is offered only when every rate is known.

#### Settings

- **Cockpit Settings**: brand, seconds between two refreshes.
- **Cockpit Dashboard**: one record for each dashboard. Show it or not, its title, its workspaces, its roles.

#### Dashboards of another app

In `hooks.py` of that app:

```python
cockpit_dashboards = ["my_app.cockpit.DASHBOARDS"]
```

In `my_app/cockpit.py`:

```python
from cockpit.registry import dashboard

DASHBOARDS = [dashboard("my_rooms", "Rooms", "my_app.cockpit.rooms", on=["Home"], needs=["Room"])]


def rooms(b):
	return {
		"kpis": [
			b.kpi("Free rooms", "box", "Room", {"status": "Free"}, now=True),
			b.kpi("Bookings", "box", "Booking", {"docstatus": 1}, date="from_date", good="up"),
		],
		"donut": b.donut("Rooms by status", "Room", "status"),
		"panels": [b.bars("Rooms by floor", "Room", "floor")],
	}
```

A figure with a `date` follows the period and is compared; `good` is `"up"` or `"down"` when a rise is good or bad.
Leave out the comparison (`compare=False`) where the documents change with age, as quotations that are still to be won.
For a panel use `b.period` as the filter of the date.

With a `key`, such as `key="my_app_bookings"`, the figure can have a target and alerts. Begin it with the name of your app, and use
it only for the same figure. `why=("customer", "branch")` names the fields by which it can say what moved it.

Run `bench migrate`. Where a client's own dashboard and a standard one want the same workspace, the client's own is
shown. `cockpit/board.py` has all the pieces: `kpi, trend, series, donut, slices, bars, by_branch, rows, table`.

#### Known limits

- Outstanding amounts are added up as they are stored, in the currency of the customer's or supplier's account.
- The financial year is that of ERPNext. Without one, or when the companies differ, it is the calendar year.
- A financial year that is longer or shorter than 12 months is compared as if it had 12.

### Installation

```bash
bench get-app https://github.com/tbocloud/cockpit
bench --site your-site install-app cockpit
```

### License

MIT.

### Cockpit

One dashboard design for the workspaces of ERPNext, HRMS, Education and the compliance apps (GST India, ZATCA, UAE VAT).

Install it and the dashboards are there: each stands at the top of its workspace. No workspace of another app is
changed, and uninstalling leaves nothing behind. A dashboard comes only when its documents exist on the site, so a
site without HRMS has no HR dashboards, one without Education has no school dashboard, and GST needs India Compliance.

- The figures are added up in the database and follow the permissions of the reader.
- A click on a figure opens exactly the records it counts.
- The dashboards refresh every minute, and rest while they are off screen.
- With several companies there is a company selector. "All companies" converts to one currency at today's rate, and
  is offered only when every rate is known.

#### Settings

- **Cockpit Settings**: brand, accent colour, theme, seconds between two refreshes.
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
		"kpis": [b.kpi("Free rooms", "box", "Room", {"status": "Free"})],
		"donut": b.donut("Rooms by status", "Room", "status"),
		"panels": [b.bars("Rooms by floor", "Room", "floor")],
	}
```

Run `bench migrate`. Where a client's own dashboard and a standard one want the same workspace, the client's own is
shown. `cockpit/board.py` has all the pieces: `kpi, trend, series, donut, slices, bars, by_branch, rows, table`.

#### Known limits

- Outstanding amounts are added up as they are stored, in the currency of the customer's or supplier's account.
- "This year" is the calendar year.

### Installation

```bash
bench get-app https://github.com/tbocloud/cockpit
bench --site your-site install-app cockpit
```

### License

MIT. The title font, Orbitron, is under the SIL Open Font License (`cockpit/public/fonts/OFL.txt`).

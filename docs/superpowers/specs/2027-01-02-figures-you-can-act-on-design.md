# Figures you can act on

Design for the next release of Cockpit. Date: 2 January 2027. Status: waiting for approval.

Lines marked **(call)** are choices made while writing this, not decisions of the product owner.

## Why

Cockpit shows owners and managers what the figures are. It does not say whether a figure is good, whether it is
enough, or why it moved. Where it hints at an answer, the hint can be wrong:

- Every rise is green, so "Paid out this month" turns green when more money leaves.
- The percentage compares the last two whole months, even on a tile that shows a year.

Frappe now ships ready-made dashboards of its own with Insights v3.50, for Frappe and ERPNext v16.60. They have
targets and alerts. More charts will not set Cockpit apart. Answers that need no setup, with the records behind
every figure, can.

**For whom:** the owner or manager of a business on ERPNext, who opens the desk, reads for a minute, and decides
what to ask about.

## Goals

An owner can read from a tile, without opening a report:

1. Is this better or worse than the same days before?
2. Is it enough, and are we on pace?
3. What moved it?

And the dashboards put less load on the server than today.

## Not in this release

- AI of any kind. The product owner has ruled it out, for this release and as a later step of this work.
- Alerts, e-mail digests, forecasts, a dashboard builder, exports.
- Work lists for department staff (approve, remind, chase).
- The history of balances. What was owed on a day last year cannot be read from today's documents.

## What would make it a failure

- A tile that says "better" when it is not. When in doubt, say nothing.
- A figure that differs from the list it opens.
- A reader learning something they may not read, through a target, a cause or the cache.
- Setup before the first useful screen.
- Breaking the dashboards of other apps. `italk` on this bench already adds its own.

## What the reader sees

```
ACME · EXECUTIVE COCKPIT        [This financial year v] [Compare: same days last year v]
1 Apr 2026 - 2 Jan 2027, against 1 Apr 2025 - 2 Jan 2026

+--------------------------------+  +--------------------------------+
| REVENUE                        |  | RECEIVABLES             today  |
| 41.2M                  __/\_/  |  | 9.8M                           |
| ▲ 12% better  (+4.4M)          |  | 14 overdue invoices            |
| [=======-|-] 69% of 60M        |  | 1.8M over the limit of 8M      |
| 4.0M behind pace               |  |                                |
|                         Why? > |  |                                |
+--------------------------------+  +--------------------------------+
```

"Why?" opens a panel below the tiles:

```
WHY REVENUE ROSE BY 4.4M            [Customer] [Item] [Branch]   x
Pushed it up                        Pulled it down
  Al Noor Trading      +3.1M          Gulf Foods          -1.2M
  Sea Star             +1.6M          Hadi Stores         -0.4M
All others             +1.3M
Total                  +4.4M
```

## The look

Cockpit takes the look of the ERPNext desk: its font, its colours and card borders, in light and dark. The neon palette,
the glow, the moving line and the Orbitron font go. It follows the desk's own theme, so its theme buttons go, and with
them the settings for theme and accent colour. **(call)** Green and red are kept for good and bad; charts use the
desk's blue, green and amber. Colours come from the desk's own variables, so a site with its own skin is followed too.

## The parts

### 1. Two kinds of figure

- **Over a period:** revenue, cash collected, new leads. It follows the period selector, and can be compared.
- **As of now:** receivables, open quotations, stock value, headcount, "today" figures. It ignores the selector,
  has no comparison, and carries the word "today".

Only a figure whose documents count by their date alone is compared. One that also depends on a status people change
later is not: last year's leads have had a year longer to reach a quote. Such a figure may follow the period, but shows
no "better" or "worse". This holds for win rate, leads that reached a quote, and applicants still open.

Averages and rates over a fixed window ("30 days") stay as they are and name their window.

### 2. Period and comparison

Periods: this month, this quarter, this financial year, and the last whole one of each. **(call:** the whole ones
are there because the first days of a period say little.**)**

- A current period runs from its first day to **today**. Today it runs to the end of the month, so documents dated
  ahead are counted. They no longer are.
- The financial year is ERPNext's Fiscal Year of the chosen company. Without one, it is the calendar year. For "All
  companies" it is used only when all share it; otherwise the calendar year. Quarters are blocks of three months
  from its first day.
- Compare with the **same days last year** (default) or the **period before**. Day 1-15 of March stands against day
  1-15. A day the other month does not have becomes its last day. Whole months stand against whole months, also when
  today happens to be the last day.
- The dates compared are always written out below the title.
- The first choice of a dashboard is the financial year; people, leave and expense dashboards start with it too. The
  reader's own choice is kept in the browser for all dashboards, as the company is.

The tile shows arrow, percentage, a word, and the difference:

| Situation | Shown |
|---|---|
| Rise is good, it rose | ▲ 12% better (+4.4M), green |
| Rise is bad, it rose | ▲ 12% worse (+4.4M), red |
| Neither | ▲ 12% more (+4.4M), no colour |
| No change | No change |
| The earlier figure is zero or negative | The difference only, no percentage |
| No documents in the earlier dates | "Nothing to compare" |

Colour never stands alone: the word says the same.

### 3. Good or bad

Each figure says whether a rise is good, bad or neither. Neither is the default, so a dashboard of another app is
never coloured by a guess.

| A rise is | Figures |
|---|---|
| Good | Revenue, cash collected, net cash flow, orders, new leads, delivered, admissions |
| Bad | Left, issues opened |
| Neither | Spend, paid out, ordered, received goods, gross pay, approved expenses, VAT, leave applications and days, joined, hours logged, appraisals |

**(call:** spend and payroll are neutral. They rise in a business that grows, and red would be as wrong as today's
green. A target with an upper limit says it properly.**)**

### 4. Which tiles change

- A figure of "this month", "this year" or "(12m)" becomes a figure over a period, and loses those words. All others
  stay as they are, also those that count everything ever recorded (total leads, units produced, inspections). The one
  exception is the quote win rate, whose 12 months become the period.
- Birthdays stay with their month.
- Where one dashboard has the same figure for a month and a year (invoiced, approved expenses), one tile remains.
- Trends stay at 12 or 24 months. They give the long view whatever the period.
- Donuts and rankings that count this month or year follow the selector. The others stay.
- The payroll dashboard keeps its last payroll month; only "Gross pay this year" follows the selector.
- GST India keeps its months, because returns are monthly. A dashboard with nothing that follows the selector does
  not show it.

### 5. Targets

- A target belongs to a figure and a company, not to a dashboard. Revenue has one target, wherever it is shown.
  "Revenue" and "Invoiced" are the same sum and so one figure; "Spend" and "Billed" likewise.
- **Over a period:** twelve monthly amounts for one financial year. The form takes one amount for the year and
  splits it evenly; the months can then be changed. A quarter or year is the sum of its months, so they always agree.
- **As of now, and rates:** one amount that holds until it is changed.
- A target is "at least" when a rise is good, "at most" when it is bad. For a neutral figure, and for one as of now,
  the person who sets it chooses.
- The tile shows a bar, the percentage, and what is missing or over.
- **Pace** is shown for the current period: whole months passed, plus the share of this month's finished days. Yesterday
  is the last finished day. Before the first finished day no pace is shown. A period that has ended says "reached" or
  "missed by".
- "All companies" shows the sum of the targets at today's rate, and only when every company has one.
- Targets need a financial year that starts on the first of a month. Otherwise the period figures have none.
- **Who:** a new role, Cockpit Target Manager, and System Managers. **(call)** They must also be allowed to see the
  figure. Changes are kept in the document's history.
- A target is for the whole company. A reader who sees only part of its records (one branch, one territory, their own)
  sees no target and cannot set one: their part against the whole would be wrong, and would tell them too much. When it
  is not certain that they see everything, it is not shown.
- It is set from the tile itself. A tile without a target shows nothing to those who cannot set one.

### 6. Why?

Shown on figures over a period that are sums or counts, when a comparison exists.

- The same figure, for both spans, by one dimension. The difference of each member is its part in the change.
- Five that pushed most each way, then "All others". The parts always add up to the change on the tile.
- Dimensions, each shown only where the site has it and the reader may read it:

| Figures | Dimensions |
|---|---|
| Revenue, invoiced, orders, delivered | Customer, item, branch |
| Spend, ordered, billed, received goods | Supplier, item, branch |
| Cash received and paid | Party, mode of payment, branch |
| Leads | Source, owner |
| Payroll, leave, expenses | Department, branch |
| Others | What the dashboard already ranks by, if anything |

- A member opens its records of the current span; if it has none there, those of the earlier span.
- For items, the amounts come from the lines. The list shows the whole invoices that contain the item, and the panel
  says so. Lines are before tax. Where the tile includes tax (orders, delivered, received goods), "Taxes and charges" is a
  row of its own. Small differences of rounding go to "All others".
- It is worked out only when asked for, not with every refresh.
- It states what moved, never the reason behind it. It is plain addition.

### 7. Less load

Today each open dashboard adds up everything again at each refresh, for each reader.

- A result is kept for the length of one refresh and shared **only between identical database queries**. Frappe writes
  the reader's permissions into the query, so two readers share a result only when they may see the same records.
- Frappe hides masked fields after the query, by name, so a sum of a masked amount may be shown today. That is closed: a
  figure whose amount is masked for the reader is left out, with its target and causes, and a masked dimension is not
  offered. Where a reader has masked fields in a doctype, nothing of it is shared.
- "Refresh now" reads afresh. "Updated" shows the age of the oldest figure on the screen.
- If the cache fails, the figures come straight from the database.

## For dashboards of other apps

Everything is added, nothing renamed. A `kpi(...)` as written today keeps its figure, note and spark line. Its monthly
percentage stays with the two month names, but without colour. `b.this_month`, `b.this_year` and `b.last_12_months`
keep their dates.

New, and optional: a stable key for the figure, its date field, whether a rise is good, and its dimensions. Without a
key there is no target; without a date, no comparison; without dimensions, no "Why?". Keys of other apps start with
the app's name. The same key must mean the same figure everywhere.

Figures worked out elsewhere (win rate, net cash flow) can give a function of the dates in place of a value. They get a
comparison and a target, but no "Why?".

## Approaches

1. **Extend the present engine. Chosen.** A figure stays a doctype with filters and learns its date, direction and
   dimensions. Keeps "no setup", the match between figure and list, and the dashboards of other apps. The price: new
   figures still need a developer.
2. **Figures as records.** Administrators build metrics on the desk. Most flexible, but a rewrite, needs setup, and
   meets Insights where it is strongest.
3. **Build on Insights.** Targets, alerts and charts for free. But it needs v16.60 and a second app on every site,
   and gives up control of the experience that is the reason to choose Cockpit.

The product owner approved the first release as described in the conversation. The first approach was recommended as
part of it.

## Constraints

- Frappe 16.0 and later below 17, Python 3.14. No new dependency. Insights is not needed.
- No workspace of another app is changed. Uninstalling removes the targets and the role as well.
- Works in light and dark, on a phone, from right to left, and by keyboard. "Why?" and the tile are separate buttons.
- All words can be translated.

## Done when

- The tile equals the list it opens, in all six periods, for every plain sum or count. Figures worked out from several
  lists (win rate, net cash flow, GST) have tests of their own.
- Comparison dates are tested for 29 February, month ends, a year from April, and a site without a Fiscal Year.
- Every cause list adds up to the change on its tile.
- Two readers with different permissions never share a result; two with the same do. Masked fields are tested.
- A reader who may not see a figure gets neither its target nor its causes from the server, whatever is asked.
- With a filled cache, a second reader with the same permissions causes no query for figures.
- The dashboards of `italk` work. Those written with `kpi(...)` are unchanged; its Academics dashboard is built from the
  standard Education one and gets the period selector with it. **(call)**
- The present tests pass. Automatic checks install ERPNext and HRMS as well; today they install only Cockpit, which
  cannot run the tests. They must also run for the `main` branch.
- It was looked at in a browser, beside the desk's own cards: light, dark, phone width, right to left, keyboard only.

## Left to the builder

Names of fields and functions, the storage of targets, the form for setting them, exact colours and spacing, how one
figure is worked out without the rest of its dashboard, and how the cache is filled when many ask at once.

## Order of work

Each step can be released by itself: 1. periods, comparison, good or bad; 2. less load; 3. targets; 4. "Why?".

# Period and comparison: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkboxes.

**Goal:** Step 1 of the design: the desk's own look, a period selector, a fair comparison, and good or bad.

**Architecture:** `period.py` is pure date arithmetic. `Board` holds the chosen span and the earlier one; a `kpi` that
names its `date` follows the span and carries the earlier figure. `api.get` takes the choice; the browser keeps it and
words the change. The look reads the desk's CSS variables, so dark mode and site skins need no code.

**Tech stack:** Frappe 16, Python 3.14, plain JavaScript in a shadow root.

**Spec:** `docs/superpowers/specs/2027-01-02-figures-you-can-act-on-design.md`. Left for later steps: figure keys,
shared cache, targets, "Why?".

## Global constraints

- No new dependency. `kpi(...)` calls of other apps keep their figure, note and spark line.
- `b.this_month`, `b.this_year`, `b.last_12_months` keep their dates.
- A tile equals the list it opens. In doubt, no "better" or "worse".
- Every word through `_()` or `__()`. Logical CSS properties. Colour never alone.
- Tests: `bench --site italk.local run-tests --app cockpit`, and `--module italk.tests.test_dashboards`.

## Review focus

1. Leads use `creation`, a date with a time: a lead made this afternoon counts today. (Task 2)
2. A browser sends a period that does not exist: the financial year is used, no error. (Task 2)
3. The earlier sum is zero though documents exist (an invoice and its credit note): difference, no percentage. (Task 2)
4. Companies with different financial years under "All companies": the calendar year. (Task 1)
5. No quotation decided in the period: the win rate shows a dash, not 0%. (Task 3)

## Task 1: the dates

**Files:** create `cockpit/period.py`, `cockpit/tests/test_period.py`.

**Produces:** `PERIODS`, `COMPARE`; `span(period, today, year_start) -> (date, date)`;
`earlier(period, compare, start, end) -> (date, date)`; `year_start(today, companies) -> date`.

`PERIODS = ("month", "quarter", "year", "last_month", "last_quarter", "last_year")`, `COMPARE = ("year", "before")`.

- [ ] Tests, with a year from 1 April:

| today | period | span | same days last year | period before |
|---|---|---|---|---|
| 2027-01-02 | year | 2026-04-01..2027-01-02 | 2025-04-01..2026-01-02 | the same |
| 2027-01-02 | quarter | 2027-01-01..2027-01-02 | 2026-01-01..2026-01-02 | 2026-10-01..2026-10-02 |
| 2027-01-02 | last_quarter | 2026-10-01..2026-12-31 | 2025-10-01..2025-12-31 | 2026-07-01..2026-09-30 |
| 2027-03-31 | month | 2027-03-01..2027-03-31 | 2026-03-01..2026-03-31 | 2027-02-01..2027-02-28 |
| 2028-02-29 | month | 2028-02-01..2028-02-29 | 2027-02-01..2027-02-28 | 2028-01-01..2028-01-31 |
| 2028-03-10 | last_month | 2028-02-01..2028-02-29 | 2027-02-01..2027-02-28 | 2028-01-01..2028-01-31 |
| 2027-01-02 | last_year | 2025-04-01..2026-03-31 | 2024-04-01..2025-03-31 | the same |

- [ ] `year_start`: from the Fiscal Year; 1 January without one, and when companies differ.
- [ ] Implement, pass, commit.

## Task 2: the engine

**Files:** modify `cockpit/board.py`, `cockpit/api.py`; test in `cockpit/tests/test_cockpit.py`.

**Produces:** `Board(company=None, period=None, compare=None)`; `b.period`, `b.earlier` as "between" filters (reading
`b.period` marks the dashboard as following); `kpi(..., date="", good="", compare=True)` where `good` is `"up"`,
`"down"` or `""`, and `value` may be a function of a "between" filter. Payload of such a tile: `before` (number or
None), `compared` (bool), `good`. `api.get(key, company, period, compare)` adds
`period: {choice, compare, start, end, from, to}` or None.

- [ ] Tests: a sum and its earlier sum; a document dated tomorrow is not counted; nothing earlier gives `before` None;
  an invoice and its credit note earlier give 0; a lead of today counts; a wrong period falls back; a `kpi` without
  `date` has no `compared`; a dashboard without followers has `period` None.
- [ ] Implement, pass, commit.

## Task 3: the dashboards

**Files:** modify `cockpit/dashboards/*.py`, `cockpit/tests/test_cockpit.py`.

- [ ] The test "every figure equals its list" runs for all six periods, on dashboards that have one.
- [ ] Directions as in the design's table. "This month", "this year" and "(12m)" leave the labels of tiles that
  follow. Invoiced and approved expenses become one tile each.
- [ ] Win rate follows without comparison, None when nothing was decided. Net cash flow gives a function.
- [ ] GST, ZATCA, last payroll month, birthdays and all other figures stay.
- [ ] Python colours become desk variables. Pass, also italk's tests, commit.

## Task 4: the screen

**Files:** modify `public/js/cockpit.bundle.js`, `public/js/icons.js`, `public/css/*.css`, `desk.py`,
`cockpit_settings.json`; delete `public/fonts/`; test `cockpit/tests/test_change.mjs` for the wording.

**Produces:** `public/js/change.js` with `change(value, before, good) -> {arrow, pct, word, tone, diff} | null`.

- [ ] Test the wording table of the design with `node --test`.
- [ ] Period and comparison selects, kept in the browser and shared by all dashboards on the page.
- [ ] Styles from the desk's variables. Theme buttons, theme and accent settings, glow, scan line, Orbitron go. Colours
  of the old palette sent by other apps are shown in the desk's.
- [ ] Look at it in a browser on `italk.local`: light, dark, phone width, right to left, keyboard.
- [ ] README; automatic checks install ERPNext and HRMS and run for `main`. Commit.

## Task 5: review

- [ ] One fresh reviewer reads the whole branch. Fix what holds, run everything again.

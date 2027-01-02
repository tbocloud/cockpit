# Alerts

Design for the release of Cockpit after "Figures you can act on". Date: 2 January 2027. Status: approved on 2 January 2027.

Lines marked **(call)** are choices made while writing this, not decisions of the product owner.

## Why

Cockpit says whether a figure is enough, but only to somebody who opens it. An owner who is busy for a week learns of a
bad month a week late. Cockpit should speak up by itself, rarely, and only about what that person asked for.

**For whom:** the owner or manager who already uses the dashboards, on a site with any of the apps Cockpit knows.

## Goals

1. A reader asks for an alert from the tile itself, in a few seconds.
2. One message when a figure goes wrong, not one each morning while it stays wrong.
3. From the message, one click leads to the figure and to what is behind it.

## Not in this release

- AI of any kind.
- Alerts that one person sets for others.
- SMS, WhatsApp, push messages; a weekly summary; alerts within minutes of an event.
- "Unusual" figures found by statistics. Only targets and amounts that people set.

## What would make it a failure

- A message with an amount its receiver may not see.
- So many messages that people stop reading them.
- "Behind" on the second day of a month, when nothing can be said yet.
- A dashboard, a login or a migrate that fails because of an alert, or because an app is missing.

## What the reader sees

Every tile that can have a target gets a bell, beside the target button. It is filled when this reader has an alert.

```
ALERT · REVENUE · ACME                                    x
[x] When this month is 10% or more off the target's pace
[ ] When this month is  (above v)  [__________]
[x] Also by e-mail
                                       [Remove]  [Save]
```

The message, in the bell of the desk:

> **Revenue is 18% behind this month.** 820,000 by yesterday's pace of 1,000,000. ACME

## The parts

### 1. An alert

- It belongs to one reader, one figure and one company, or "All companies". It holds the choices of the form above.
- Any reader of the figure may set one, for themselves only. No role is needed.
- The same figure on several dashboards has one alert. It shows the same everywhere.
- Each reader has a list of their own alerts on the desk, where they can be removed. Nobody else sees them there, except
  System Managers, who may read and remove the alerts of others but not change them. **(call)**
- At least one condition must be chosen. Saving again changes the alert and starts it afresh: what was already told may
  be told once more.

### 2. When a condition is met

It always looks at **this month**, whatever period the dashboard shows. The month comes from today's date on the site.

| Figure | Against the target | Against an own amount |
|---|---|---|
| Sum or count over a period, target "at least" | 10% or more below the pace, from the 8th | Above: as soon as it is passed. Below: only when the month has ended |
| The same, target "at most" | 10% or more above the pace, from the 8th; or above the whole month's target, on any day | The same |
| Rate over a period (win rate) | On the wrong side of the target, from the 8th | Above or below, from the 8th |
| As of now (receivables, stock value) | On the wrong side of the target | Above or below |

- Pace is the one on the tile: the month's target times the share of its finished days.
- **The month that ended** is judged once more, for sums and counts, by the first check from the 3rd of the next month on.
  **(call:** two days for late entries.**)** The whole month's target then takes the place of the pace. This is when
  "below" is judged, since a sum is small at the start of every month; it also finds what went wrong on the last day.
  What was already told for that month is not told again. A month that ended before the alert was saved is not judged.
- For "at most", running 10% above the pace and passing the whole month's target are two conditions. Each is told once,
  so an early warning does not hide that the limit was really passed.
- The choice "off the target's pace" is offered where the reader sees a target. Where there is none, the form says so. If
  the target is removed later, that condition is silent until there is one again.
- A reader who sees only part of a company's records gets no target, as today. They can use an own amount; it is
  compared with what their own tile shows.
- An own amount is in the currency of the tile. If that currency changes later, the condition is silent until the alert
  is saved again. **(call)**

### 3. One message, then silence

- Each condition remembers whether it was told. It is told when it is met and was not told before.
- It is forgotten when the condition is no longer met. For a figure over a period it is remembered for each month by
  itself, so a new month starts afresh.
- The same condition is never told twice within 7 days (for a figure over a period: of the same month), so a figure that swings around its limit does not ring daily.
  If it is met again within those days and still is when they are over, it is told then. **(call)**
- An alert set on a figure that is already wrong is told at the next check.
- There is no message that all is well again. **(call)**

### 4. The check

- Once a day, at 7:00 in the time zone of the site. **(call)** A check that was missed is not made up for; the next one
  sees the same state.
- The figures are worked out **as the receiver**, through the same code as their dashboard, in the same way and with the
  same permissions. The amount in a message is the amount on the tile for this month at that time.
- Each reader is a job of its own in the background. An error for one reader goes to the error log and does not stop
  the others.
- "Told" is saved together with the message in the bell. An e-mail that fails does not cause a second message.
- Nothing is checked, and nothing is said, when: the user is disabled; the dashboard is switched off or not for this
  reader; the figure may not be read or is masked; its app is no longer installed; the figure has no value. The alert
  stays and works again when the reason is gone.

### 5. How it arrives

- **Bell:** one entry for each condition, as a Frappe notification of the type "Alert". Who switched off notifications
  in their own settings gets none, and no e-mail either.
- **E-mail:** one for each reader and day, with all that was told that day to alerts that ask for e-mail. Cockpit sends
  it, because Frappe would send one for every bell entry. It respects the reader's switch for e-mail notifications.
- Words, numbers and dates are in the language of the receiver, amounts with the currency.
- **The click** opens a dashboard that shows the figure and that the reader may see, with the company of the alert and
  this month, or the last month when the message is about the month that ended. The tile is scrolled to and marked. "Why?" opens with it
  where the tile has it; the other figures open their list from the tile as always. The period and company that the
  reader had chosen for themselves are not overwritten.
- The form says when nothing can arrive: when the scheduler of the site is off, and, beside the e-mail box, when there
  is no outgoing e-mail account.

### 6. A new figure: overdue receivables

Today overdue invoices are only a count in a note. A new tile "Overdue receivables" shows their amount: submitted sales
invoices with something outstanding and a due date before today. It is as of now, more is bad, and it can have a target.
It is on the Finance and Sales dashboards. **(call)** "Receivables" keeps its tile and its note.

### 7. Apps

- ERPNext, HRMS, Education and the tax apps all get alerts, because they belong to the figure and not to a dashboard.
  Dashboards of other apps get them too, for every figure with a key; nothing has to be changed in them.
- No app is required. On a site without HRMS there are no HR dashboards and so no HR alerts. When an app is removed,
  its alerts are silent and can be removed from the list.

## Approaches

1. **Everyone sets their own. Chosen by the product owner.** Only those who want a message get it. The price: each
   person has to switch it on once.
2. **A manager sets them for others.** Control in one place, but messages that nobody asked for are soon ignored.
3. **Frappe's own Notification rules.** Nothing to build, but they look at one document at a time. They cannot see a
   sum, a target or a pace.

## Constraints

- Frappe 16.0 and later below 17. Notification types changed within Frappe 16; "Alert" must work before and after.
- No AI, no new dependency, no change to other apps. Uninstalling Cockpit removes the alerts.
- Works in light and dark, on a phone, from right to left, and by keyboard. All words can be translated.
- A renamed company takes its alerts along, as with targets. When a user is deleted, so are their alerts.

## Done when

- Each row of the table in part 2 is tested on both sides of its limit, with the 7th, the 8th and the 3rd of a month, a sum
  that passes its limit on the last day, and a check that was missed on the 3rd.
- Ten checks of a figure that stays wrong give one message. Swinging, a new month and a changed alert are tested.
- Two readers with different permissions and the same alert each get the amount of their own tile. Who loses the
  permission, or gets a masked field, hears nothing.
- Three alerts on one morning give three bell entries and one e-mail.
- A failing figure or reader does not stop the others.
- Nobody but a System Manager can read or remove the alert of another reader, and nobody can change it, whatever is
  asked of the server.
- The automatic checks also run on a site with **only ERPNext and Cockpit**, and a test removes an app's figure under
  an alert.
- It was looked at in a browser: the form, the message and the click, in light, dark, phone width and right to left, by
  keyboard, and once in a real desk with a logged-in user.

## Left to the builder

Names of fields and functions, how alerts are stored, the exact words, icons and spacing, how the click carries its
choices, how the month's figures are worked out without the rest of a dashboard, and how the jobs are spread.

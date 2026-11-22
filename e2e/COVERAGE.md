# E2E coverage inventory

Generated 2026-10-31 from two extraction commands, run from the repo root:

```bash
# 1. Every route (53 rules + /static): 
(cd app && FLASK_TESTING=1 SECRET_KEY=x SQLALCHEMY_DATABASE_URI=sqlite:// flask routes)
# 2. Every form, confirm/alert dialog and tab/modal/collapse/dropdown toggle in the templates (91 lines):
grep -nE '<form|data-confirm=|confirm\(|alert\(|data-bs-toggle="(tab|modal|collapse|dropdown)"' app/templates/*.html
```

**Roles:** the app has no login, so there is one role, the *visitor*. Every row is that role.
Register, verify, login, logout, password reset and 2FA do not exist. The cross-cutting flows
that do exist are the language switch, the theme colours, the PWA/offline mode and the
per-client rate limit.

**Items: 150 · ✅ 148 · ❌ 2** (both (c), covered by pytest). `tests/test_lists_agree.py` checks the route rows
against `app.url_map` and these counts against the rows.
Tests: `npx playwright test --list` (115 tests in 16 files, including the setup step). File names below are relative to
`e2e/tests/`. "sweep" = `sweep.spec.ts › visitor (no login) › …`.

## 1. Routes (`flask routes`) × visitor

| # | Route | Methods | Test |
|---|---|---|---|
| 1 | `/` | GET | ✅ sweep › page: dashboard |
| 2 | `/transaction/add` | GET | ✅ sweep › page: add transaction |
| 3 | `/transaction/add` | POST (expense) | ✅ add-transaction.spec.ts › expense › split between two debtors, the buyer's own item is not recorded |
| 4 | `/transaction/add` | POST (deposit/withdrawal) | ✅ add-transaction.spec.ts › deposit and withdrawal › deposit then withdrawal move the balance |
| 5 | `/transactions` | GET | ✅ sweep › page: all transactions; transactions.spec.ts › month view: day groups, details, totals per type, user links |
| 6 | `/search` | GET | ✅ sweep › page: search, page: search results |
| 7 | `/user/<id>` | GET | ✅ sweep › page: user detail |
| 8 | `/user/add` | POST | ✅ users.spec.ts › add a user from Settings → Users |
| 9 | `/user/<id>/edit` | POST | ✅ users.spec.ts › edit dialog: change everything, validation, cancel |
| 10 | `/user/<id>/toggle-active` | POST | ✅ users.spec.ts › deactivate and reactivate on the detail page |
| 11 | `/transaction/<id>/edit` | GET | ✅ sweep › page: edit transaction |
| 12 | `/transaction/<id>/edit` | POST | ✅ transactions.spec.ts › edit › expense items: the amount follows the items, balances follow the amount |
| 13 | `/transaction/<id>/delete` | POST | ✅ transactions.spec.ts › delete: cancelled confirm keeps it, confirmed delete reverses balances |
| 14 | `/receipt/<path>` | GET | ✅ sweep › JSON and asset routes; add-transaction.spec.ts › expense › receipt: a PDF is stored and linked, other file types are refused |
| 15 | `/analytics` | GET | ✅ sweep › page: charts |
| 16 | `/analytics/data` | GET | ✅ analytics.spec.ts › filters: users and dates drive every chart |
| 17 | `/settings` | GET | ✅ sweep › page: settings, page: settings tab general/email/common-items/backup/templates/users |
| 18 | `/settings/general` | POST | ✅ global/general.spec.ts › language: the whole UI switches to German and back |
| 19 | `/settings/email` | POST | ✅ global/email.spec.ts › credentials form: saved, password kept when left blank, port suggestion |
| 20 | `/settings/send-now` | POST | ✅ global/email.spec.ts › Send Now: every opted-in user gets their balance, the admin a summary |
| 21 | `/settings/email/clear-log` | POST | ✅ global/email.spec.ts › Send Now: every opted-in user gets their balance, the admin a summary |
| 22 | `/settings/schedule` | POST | ✅ global/email.spec.ts › auto-schedule: enable, the summary line, disable |
| 23 | `/settings/common` | POST | ✅ global/autocollect.spec.ts › switching autocomplete off empties every suggestion list |
| 24 | `/settings/common-items/add` | POST | ✅ common.spec.ts › item names: add, no duplicates, autocomplete, remove |
| 25 | `/settings/common-items/<id>/delete` | POST | ✅ common.spec.ts › item names: add, no duplicates, autocomplete, remove |
| 26 | `/settings/common-descriptions/add` | POST | ✅ common.spec.ts › descriptions: add and remove |
| 27 | `/settings/common-descriptions/<id>/delete` | POST | ✅ common.spec.ts › descriptions: add and remove |
| 28 | `/settings/common-prices/add` | POST | ✅ common.spec.ts › prices: comma input, display, invalid input, remove |
| 29 | `/settings/common-prices/<id>/delete` | POST | ✅ common.spec.ts › prices: comma input, display, invalid input, remove |
| 30 | `/settings/common-blacklist/add` | POST | ✅ common.spec.ts › blacklists: item, description and price (normalised) |
| 31 | `/settings/common-blacklist/<id>/delete` | POST | ✅ common.spec.ts › blacklists: item, description and price (normalised) |
| 32 | `/settings/common-auto` | POST | ✅ global/autocollect.spec.ts › auto-collect: schedule, Run Now promotes frequent values, blacklist wins, debug log |
| 33 | `/settings/common-auto/run` | POST | ✅ global/autocollect.spec.ts › auto-collect: schedule, Run Now promotes frequent values, blacklist wins, debug log |
| 34 | `/settings/common-auto/clear-log` | POST | ✅ global/autocollect.spec.ts › auto-collect: schedule, Run Now promotes frequent values, blacklist wins, debug log |
| 35 | `/api/common-items` | GET | ✅ sweep › JSON and asset routes; common.spec.ts › item names: add, no duplicates, autocomplete, remove |
| 36 | `/api/common-descriptions` | GET | ✅ sweep › JSON and asset routes; common.spec.ts › descriptions: add and remove |
| 37 | `/api/common-prices` | GET | ✅ sweep › JSON and asset routes; add-transaction.spec.ts › expense › autocomplete suggestions come from the common lists |
| 38 | `/settings/templates` | POST | ✅ global/templates.spec.ts › weekly email text: placeholders, blank lines, preview, reset with confirm |
| 39 | `/settings/templates/reset` | POST | ✅ global/templates.spec.ts › weekly email text: placeholders, blank lines, preview, reset with confirm |
| 40 | `/settings/templates/preview/email` | GET | ✅ sweep › email preview /settings/templates/preview/email |
| 41 | `/settings/templates/preview/admin-summary` | GET | ✅ sweep › email preview /settings/templates/preview/admin-summary |
| 42 | `/settings/templates/preview/backup` | GET | ✅ sweep › email preview /settings/templates/preview/backup |
| 43 | `/settings/icon` | POST | ✅ global/templates.spec.ts › app icon: regenerate, upload, refuse bad files, reset |
| 44 | `/settings/backup` | POST | ✅ global/backup.spec.ts › schedule: enable with retention, summary line, debug log, disable |
| 45 | `/settings/backup/create` | POST | ✅ global/backup.spec.ts › create, download and delete a backup |
| 46 | `/settings/backup/clear-log` | POST | ✅ global/backup.spec.ts › schedule: enable with retention, summary line, debug log, disable |
| 47 | `/backups/download/<file>` | GET | ✅ global/backup.spec.ts › create, download and delete a backup |
| 48 | `/backups/delete/<file>` | POST | ✅ global/backup.spec.ts › create, download and delete a backup |
| 49 | `/backups/upload-chunk` | POST | ✅ global/backup.spec.ts › upload a downloaded backup and restore it: later changes are undone |
| 50 | `/backups/restore/<file>` | POST | ✅ global/backup.spec.ts › upload a downloaded backup and restore it: later changes are undone |
| 51 | `/health` | GET | ✅ sweep › JSON and asset routes |
| 52 | `/manifest.json` | GET | ✅ sweep › JSON and asset routes; pwa.spec.ts › manifest, theme colour and icons are linked |
| 53 | `/sw.js` | GET | ✅ sweep › JSON and asset routes; pwa.spec.ts › service worker › installs, and shows the offline page when the network is gone |
| 54 | `/offline` | GET | ✅ sweep › page: offline page |
| 55 | `/favicon.ico` | GET | ✅ sweep › JSON and asset routes |
| 56 | `/static/<path>` | GET | ✅ sweep › JSON and asset routes (money.js); pwa.spec.ts › manifest, theme colour and icons are linked (icons) |
| 57 | `/unsubscribe/<token>` | GET, POST | ✅ global/email.spec.ts › unsubscribe: the link asks first, its button and the one-click POST stop the weekly email |

## 2. Features, forms, dialogs (template extraction)

| # | Item | Test |
|---|---|---|
| 58 | Navbar links, brand, search box (base.html) | ✅ pwa.spec.ts › navbar links and brand; search.spec.ts › text matches description, notes and item names; % and _ are literal |
| 59 | Navbar collapse toggler (phone) | ✅ pwa.spec.ts › phone: the menu collapses behind the toggler |
| 60 | Flash toasts | ✅ transactions.spec.ts › delete: cancelled confirm keeps it, confirmed delete reverses balances |
| 61 | Dashboard: balances table, links, positive/negative colours | ✅ users.spec.ts › user detail: details, history with paid/received, items and notes; global/templates.spec.ts › custom colours: hex box and picker stay in sync, the preset turns Custom |
| 62 | Dashboard: recent transactions, "View All Transactions" | ✅ global/general.spec.ts › dashboard options: email column and recent transactions |
| 63 | Dashboard: quick actions (Record Expense / Add Money / Withdraw Money) | ✅ add-transaction.spec.ts › deposit and withdrawal › quick actions open the matching tab |
| 64 | Dashboard: empty state ("No users yet.", "No transactions yet.") | ❌ (c) needs a database without active users, which the shared stack never is; `tests/test_routes.py::test_index_page` checks both texts |
| 65 | Add Transaction tabs Expense / Deposit / Withdrawal | ✅ add-transaction.spec.ts › deposit and withdrawal › quick actions open the matching tab |
| 66 | Expense: Add Item / remove item, live total, "owed to the buyer" note | ✅ add-transaction.spec.ts › expense › Add Item and remove buttons change the rows and the total |
| 67 | Expense: alert "Please add at least one item!" / incomplete row / bad price | ✅ add-transaction.spec.ts › expense › client-side checks: no items, incomplete row, bad price |
| 68 | Expense: required fields (browser validation) | ✅ add-transaction.spec.ts › expense › required fields block the submit |
| 69 | Expense: only the buyer's own items (server error) | ✅ add-transaction.spec.ts › expense › server-side: an expense of only the buyer's own items is rejected |
| 70 | Expense: receipt upload (PDF ok, .txt refused), receipt link | ✅ add-transaction.spec.ts › expense › receipt: a PDF is stored and linked, other file types are refused |
| 71 | Autocomplete datalists (items, descriptions, prices) | ✅ add-transaction.spec.ts › expense › autocomplete suggestions come from the common lists |
| 72 | Deposit / withdrawal forms, overdraw, notes | ✅ add-transaction.spec.ts › deposit and withdrawal › deposit then withdrawal move the balance |
| 73 | Amount validation (not a number, zero, negative, exponent) | ✅ add-transaction.spec.ts › deposit and withdrawal › invalid amounts are refused and change nothing |
| 74 | Tampered or stale forms (unknown user, unknown type, no buyer, a member deactivated meanwhile) | ✅ add-transaction.spec.ts › deposit and withdrawal › tampered forms: unknown user and unknown type; add-transaction.spec.ts › deposit and withdrawal › a form left open while its member is deactivated is refused, nothing is booked |
| 75 | Month view: day headers, items/notes row, receipt button, totals per type | ✅ transactions.spec.ts › month view: day groups, details, totals per type, user links |
| 76 | Month view: previous/next, jump month/year selects, next disabled on current month | ✅ transactions.spec.ts › month navigation: previous/next, jump selects, current month |
| 77 | Month view: empty month | ✅ transactions.spec.ts › empty month |
| 78 | Delete transaction: confirm dialog (cancel and accept), balances reversed — month view | ✅ transactions.spec.ts › delete: cancelled confirm keeps it, confirmed delete reverses balances |
| 79 | Delete transaction — search results | ✅ search.spec.ts › edit and delete from the results |
| 80 | Delete transaction — user detail (and its Edit link) | ✅ users.spec.ts › edit and delete a transaction from the user page |
| 81 | Edit expense: items, read-only amount, add/remove rows | ✅ transactions.spec.ts › edit › expense items: the amount follows the items, balances follow the amount |
| 82 | Edit expense: remove every item → amount editable | ✅ transactions.spec.ts › edit › removing every item makes the amount editable again |
| 83 | Edit: alert on a bad item price | ✅ transactions.spec.ts › edit › a bad item price is caught before saving |
| 84 | Edit: amount, to-user, date (moves month), new receipt, remove receipt | ✅ transactions.spec.ts › edit › deposit: amount, user, date and receipt |
| 85 | Edit: invalid amount / unknown user | ✅ transactions.spec.ts › edit › invalid amount and unknown user are refused, nothing changes |
| 86 | Edit: Cancel | ✅ transactions.spec.ts › edit › cancel goes back to the month without saving |
| 87 | Search: hint before searching, no results | ✅ search.spec.ts › before searching, and no results |
| 88 | Search: text in description / notes / item names, literal % and _ | ✅ search.spec.ts › text matches description, notes and item names; % and _ are literal |
| 89 | Search: advanced filters collapse, type, user, dates, amounts, receipt | ✅ search.spec.ts › advanced filters: type, user, dates, amounts, receipt |
| 90 | Search: pagination keeps the filters | ✅ search.spec.ts › pagination keeps the query and filters |
| 91 | Add user form (options), Users tab table | ✅ users.spec.ts › add a user from Settings → Users |
| 92 | Add user: duplicate name/email (case-insensitive), bad email, too long, blank | ✅ users.spec.ts › add user: validation messages |
| 93 | User detail: email, balance, member since, paid/received history, items, notes, back link | ✅ users.spec.ts › user detail: details, history with paid/received, items and notes |
| 94 | User detail: empty history, pagination | ✅ users.spec.ts › user detail: empty history and pagination |
| 95 | Edit user dialog (modal): cancel, close, save, duplicate email, bad date | ✅ users.spec.ts › edit dialog: change everything, validation, cancel |
| 96 | Deactivate/reactivate on the detail page; hidden everywhere else | ✅ users.spec.ts › deactivate and reactivate on the detail page |
| 97 | Deactivate (confirm) / reactivate on the Users tab | ✅ users.spec.ts › deactivate (with confirm) and reactivate on the Users tab |
| 98 | Charts: first load (last 90 days, all users) | ✅ analytics.spec.ts › first load: the last 90 days of every active user |
| 99 | Charts: users dropdown (clear/select all, n of m), dates, Apply, 4 tabs, By Amount/By Count | ✅ analytics.spec.ts › filters: users and dates drive every chart |
| 100 | Charts: empty states (no users, no transactions, no items) | ✅ analytics.spec.ts › empty states: no users ticked, and a period without transactions |
| 101 | Charts: quick ranges 30/90/365/All | ✅ analytics.spec.ts › quick ranges count back from today |
| 102 | Charts: error box when the data request fails | ✅ analytics.spec.ts › a failing data request shows the error box |
| 103 | Charts: Print / PDF button, print layout, before/afterprint | ✅ analytics.spec.ts › print: the button prints, print media shows only the header and the active chart |
| 104 | Settings tabs, remembered tab after a save | ✅ sweep › page: settings tab …; common.spec.ts › item names: add, no duplicates, autocomplete, remove |
| 105 | General: language (whole UI, html lang, flashes, offline page) | ✅ global/general.spec.ts › language: the whole UI switches to German and back |
| 106 | General: timezone | ✅ global/general.spec.ts › timezone: stored times are shown in the chosen zone |
| 107 | General: decimal separator, currency symbol | ✅ global/general.spec.ts › decimal comma and currency symbol everywhere amounts appear |
| 108 | General: email column on the dashboard, recent transactions count (incl. 0) | ✅ global/general.spec.ts › dashboard options: email column and recent transactions |
| 109 | General: default empty item rows (incl. 0) | ✅ global/general.spec.ts › default empty item rows on the expense form |
| 110 | General: site admin (hidden on dashboard, enables admin emails, inactive admin stays) | ✅ global/general.spec.ts › site admin: hidden from the dashboard, enables the admin emails |
| 111 | Email: credentials, password kept, encryption → port suggestion, EHLO name and site URL with their help texts | ✅ global/email.spec.ts › credentials form: saved, password kept when left blank, port suggestion |
| 112 | Email: invalid port, EHLO name, site URL; over-long values clipped | ✅ global/email.spec.ts › invalid port, EHLO name and site URL are refused by the server; over-long values are clipped to what the database holds, not a server error |
| 113 | Email: Send Now (Mailpit), opt-out, admin summary, debug log, Clear Log confirm | ✅ global/email.spec.ts › Send Now: every opted-in user gets their balance, the admin a summary |
| 114 | Email: SMTP failure | ✅ global/email.spec.ts › a broken SMTP server: every send fails, and the failures are logged |
| 115 | Email: sending switched off | ✅ global/email.spec.ts › sending switched off: Send Now does nothing |
| 116 | Email: auto-schedule switch shows/hides fields, summary line | ✅ global/email.spec.ts › auto-schedule: enable, the summary line, disable |
| 117 | Scheduled runs firing (email, auto-collect, backup + status email to the admin) | ❌ (c) the jobs run in the app's own clock; `tests/test_backup.py::test_backup_job_prunes_to_keep_and_mails_admin` runs the backup job (retention pruning, status mail to the admin), `tests/test_email_sending.py::test_backup_status_mail_failure_is_logged` its mail failure, `tests/test_validation.py::test_timezone_change_reschedules_backup_job` / `test_broken_schedule_settings_do_not_block_startup` the scheduling; the e2e suite drives the same code through Send Now / Run Now / Create Backup Now |
| 118 | Common: global autocomplete switch | ✅ global/autocollect.spec.ts › switching autocomplete off empties every suggestion list |
| 119 | Common: item names add (no duplicates) / remove confirm | ✅ common.spec.ts › item names: add, no duplicates, autocomplete, remove; over-long values are clipped to what the database holds, not a server error |
| 120 | Common: descriptions add / remove confirm | ✅ common.spec.ts › descriptions: add and remove |
| 121 | Common: prices (comma input) add / invalid / remove confirm | ✅ common.spec.ts › prices: comma input, display, invalid input, remove |
| 122 | Common: three blacklists add / remove, price normalised, invalid | ✅ common.spec.ts › blacklists: item, description and price (normalised) |
| 123 | Common: server checks (blank, invalid type, unknown ids → 404) | ✅ common.spec.ts › server-side checks: blank values and unknown ids |
| 124 | Auto-collect: switch, thresholds, schedule, summary line, Run Now, blacklist, debug log, Clear Log | ✅ global/autocollect.spec.ts › auto-collect: schedule, Run Now promotes frequent values, blacklist wins, debug log |
| 125 | Backup: Create Backup Now, list, Download, Delete confirm | ✅ global/backup.spec.ts › create, download and delete a backup |
| 126 | Backup: delete/restore unknown or invalid file name | ✅ global/backup.spec.ts › delete: unknown and invalid file names |
| 127 | Backup: chunked upload with progress, page reload, Restore confirm (cancel, accept), safety backup | ✅ global/backup.spec.ts › upload a downloaded backup and restore it: later changes are undone |
| 128 | Backup upload: alerts (no file, empty file, over 2 GB), not an archive | ✅ global/backup.spec.ts › upload: no file, an empty file, a too large file, not an archive |
| 129 | Backup: schedule, retention, admin-email switch disabled without admin, debug log | ✅ global/backup.spec.ts › schedule: enable with retention, summary line, debug log, disable |
| 130 | Templates: preset theme → pickers, navbar/theme-color/manifest recoloured | ✅ global/templates.spec.ts › preset theme fills the pickers and recolours the app |
| 131 | Templates: hex box ↔ picker, preset turns Custom, balance colours | ✅ global/templates.spec.ts › custom colours: hex box and picker stay in sync, the preset turns Custom |
| 132 | Templates: weekly email texts, placeholders, blank line omitted, Preview (new tab), Reset confirm | ✅ global/templates.spec.ts › weekly email text: placeholders, blank lines, preview, reset with confirm |
| 133 | Templates: stored per language | ✅ global/templates.spec.ts › templates are kept per language |
| 134 | Templates: admin summary (include emails), backup preview | ✅ global/templates.spec.ts › admin summary and backup previews; email addresses in the summary |
| 135 | App icon: regenerate, upload (none / gif / broken / png), reset | ✅ global/templates.spec.ts › app icon: regenerate, upload, refuse bad files, reset |
| 136 | PWA: service worker, offline page, Retry | ✅ pwa.spec.ts › service worker › installs, and shows the offline page when the network is gone |

## 3. Error states and cross-cutting

| # | Item | Test |
|---|---|---|
| 137 | 404 page: unknown user / transaction / receipt / backup file / route; POST actions on unknown ids | ✅ sweep › error states: 404 for unknown ids, files and routes; users.spec.ts › unknown user ids answer 404 on every user action |
| 138 | Form without CSRF token: back to the form with "The form has expired" | ✅ errors.spec.ts › a form posted without its CSRF token is refused with a message (every POST route: `tests/test_route_walk.py`) |
| 139 | 429: per-client rate limit, message, other clients unaffected | ✅ errors.spec.ts › rate limit: the 11th new user within a minute is refused with a message; errors.spec.ts › rate limit is per client: another client can still add users (all five limits: `tests/test_route_walk.py`) |

## 4. The same action twice in a row

Every other test does an action once on a fresh page; these do it twice, by mouse and keyboard
(`repeat.spec.ts`, and the `twice:` tests of the global specs).

| # | Item | Test |
|---|---|---|
| 140 | Edit user dialog: Cancel / × / Escape drop the typed values, the next Save stores none | ✅ repeat.spec.ts › edit member dialog: Cancel, × and Escape drop what was typed, the next Save stores none of it |
| 141 | Two users added in a row | ✅ repeat.spec.ts › two members added in a row on the Users tab |
| 142 | Two expenses in a row (the second form starts empty) | ✅ repeat.spec.ts › two expenses in a row: the second form starts empty, both are recorded |
| 143 | Double-clicked submit (expense, deposit) records once | ✅ repeat.spec.ts › a double-clicked submit records once |
| 144 | Back after a submit, send the form again | ✅ repeat.spec.ts › Back after a deposit: the form can be sent again |
| 145 | Add Item twice | ✅ repeat.spec.ts › Add Item twice: two new empty rows, both counted |
| 146 | One transaction edited twice, balance after each | ✅ repeat.spec.ts › one deposit edited twice: the balance follows each edit |
| 147 | Auto-collect Run Now twice (no duplicate, no empty suggestion) | ✅ global/autocollect.spec.ts › twice: Run Now a second time adds nothing more, and never an empty suggestion |
| 148 | Unsubscribe link used twice | ✅ global/email.spec.ts › twice: the unsubscribe link used a second time still works, and no mail follows |
| 149 | Two backups in a row (newest first) | ✅ global/backup.spec.ts › twice: two backups in a row, then a refused upload and a good one |
| 150 | A good backup upload after a refused one | ✅ global/backup.spec.ts › twice: two backups in a row, then a refused upload and a good one |

Not counted as items: the docs tour (`e2e/docs/`, its own render check) and the German
translation of every string (covered by `pybabel` catalogs and `tests/test_i18n.py`; the
e2e suite switches the language once, #105, plus the German blacklist messages,
`global/general.spec.ts › German blacklist messages name the list in German`).

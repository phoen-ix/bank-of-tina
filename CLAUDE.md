# Bank of Tina

Self-hosted Flask/MariaDB web app for tracking shared expenses and balances in a small office.
No login; all configuration happens in the web UI (Settings). Runs in Docker on port 5000.
Repo `https://github.com/phoen-ix/bank-of-tina`, branch `main`. README.md is bilingual (German first,
then English); the user manual is `docs/manual.de.md` / `docs/manual.md`.

## Commands

```bash
pip install --require-hashes --no-deps -r requirements-dev.lock  # deps: pyproject.toml
mise x uv@0.13.10 -- bash scripts/lock.sh           # after a pyproject.toml change: rewrite both locks
FLASK_TESTING=1 python -m pytest tests/ -v          # SQLite in-memory, no services needed; coverage of app/ held at 85 %
TEST_DATABASE_URL=mysql+pymysql://u:p@127.0.0.1:24106/db python -m pytest  # throwaway MariaDB (CI job test-mariadb)
python -m pytest --no-cov tests/test_health.py      # a subset: `--no-cov`, or the coverage gate fails it
python -m pytest --collect-only -q --no-cov | tail -1  # how many tests there are
ruff check . && ruff format --check .               # lint + format (ruff.toml), as in CI

flask db migrate -m "description"   # from app/, against a DB at the current head; runs on next start

# i18n, from the repo root so the #: references keep their app/ prefix
pybabel extract -F app/babel.cfg -k _ -k gettext -k lazy_gettext -o app/translations/messages.pot app
pybabel update -i app/translations/messages.pot -d app/translations
# edit app/translations/de/LC_MESSAGES/messages.po (new "fuzzy" guesses are usually wrong)
pybabel compile -d app/translations

# Node 26 + Docker for both:
cd e2e && npm ci && npx playwright install chromium && cd ..
PORT_BASE=24100 scripts/e2e.sh [playwright args]       # e2e suite (e2e/tests, e2e/COVERAGE.md)
PORT_BASE=24100 scripts/docs-screenshots.sh            # docs screenshots (both languages), then oxipng them
```

On the fleet VM, Docker runs go through the fleet's `slot` gate (`slot heavy bank-of-tina -- …`);
`fleet check bank-of-tina` runs install/test/audit.

## Invariants

**Money**
- Every amount is `Decimal` / `db.Numeric(12, 4)` (4 decimals so split items like 0.3975 stay exact); the
  frontend mirrors it in `static/js/money.js` (integer units of 1/10000). Never floats.
- Read form amounts with `parse_amount()` (catch `InputError`), display with `fmt_amount()` / `|money`.
  Wrap a balance in `Decimal(str(...))` before arithmetic (PyMySQL may hand back floats).
- Change balances only via `adjust_balance()` / `apply_balance_effect()` (one atomic SQL
  `balance = balance + :delta`, safe across gunicorn threads). The stored `User.balance` is the source of
  truth - never recalculate it from transactions.
- Each route commits exactly once (rollback on `InputError`); edit/delete POSTs lock the transaction row
  (`with_for_update`) so a double submit can't reverse it twice. Validate before touching balances.

**Dates and time**
- Stored dates are naive UTC; form dates are local (the `timezone` setting). Convert input with
  `parse_local_datetime()` / `local_to_utc()`, filter with `local_days_utc()` / `local_month_utc()`
  (half-open `[start, end)`), display with `|localdt`.
- `datetime.now()` is UTC in Docker: use `now_local()` for display and filenames,
  `datetime.now(UTC).replace(tzinfo=None)` for stored values. `get_app_tz()` caches on `g`.

**Templates and frontend**
- No user data inside `<script>`: pass values with `|tojson`, or render HTML in a `<template>` element
  and clone it (see `add_transaction.html`). Translated JS strings: `{{ _('...')|tojson }}`, never
  `'{{ _('...') }}'` (gettext output is not escaped).
- CSP is nonce-based (`script-src 'self' 'nonce-…'`): no inline event handlers; scripts carry
  `nonce="{{ csp_nonce }}"`. All frontend libraries are self-hosted under `static/vendor/` - no CDN.
- `sw.js` cache constant is `'bot-v3'`; bump it when `offline.html` changes (`tests/test_lists_agree.py` pins
  it to the page's hash).

**Code structure**
- Never import from `app.py`; import `db`, `csrf`, `scheduler`, `limiter`, `babel` from `extensions.py`.
- SQLAlchemy 2.0 style only: `db.session.get()`, `db.session.execute(db.select(...))`, `db.paginate()`.
  Never `Model.query`.
- Blueprint `url_for` is prefixed: `main.index`, `settings_bp.settings`, `analytics_bp.analytics`.
- `email_service.py` imports stdlib `html`; never name a local variable `html` in a function that calls
  `html.escape()` (it becomes an unbound local - this crashed scheduled emails once).
- Log models and `Setting.value` clip to the column length (`@validates`), settings routes clip free text
  with `_form_text()` before the duplicate check: MariaDB strict mode rejects over-long strings.
- `migrations/env.py` applies `alembic.ini` logging only when nothing configured logging yet - otherwise
  `fileConfig()` disables every app logger after the startup `upgrade()`.

**Scheduler and process model**
- Exactly one gunicorn worker (APScheduler must exist once); it runs 4 threads, so request code must be
  thread-safe.
- Scheduler jobs receive `app` and use `with app.app_context():`; wrap `_()` in
  `with force_locale(get_setting('language', 'de')):`. Never import `app` in service modules.
- `FLASK_TESTING=1` skips DB init, migrations and scheduler start at import time.

**i18n**
- Wrap every UI string: `_()` in Python, `{{ _('...') }}` in Jinja, `lazy_gettext` for module-level
  constants. Then extract/update/compile; commit both `.po` and `.mo`.
- Transaction types are stored in English (`expense`, `deposit`, `withdrawal`); translate at display
  time with `|tx_type`.
- Email templates (`tpl_*`) are stored per language (`tpl_email_subject_de`) and only when customized:
  saving a value equal to the default (or resetting) deletes the row; `get_tpl()` falls back to
  `TEMPLATE_DEFAULTS_DE` / `TEMPLATE_DEFAULTS`. Colour keys are language-independent.

**Docker, config, security**
- The app has no defaults for `DB_USER`/`DB_PASSWORD` and refuses the example `SECRET_KEY`; compose
  requires `SECRET_KEY`, `DB_PASSWORD`, `DB_ROOT_PASSWORD` (`:?`).
- No login: compose publishes `${BIND_ADDRESS:-127.0.0.1}:5000`. `BEHIND_PROXY=1` enables `ProxyFix` for
  exactly one reverse proxy.
- `/uploads`, `/backups` and `/app/static/icons` are bind mounts: clear their contents, never `rmtree`
  the directories. App code in the image is root-owned; the app runs as UID 1000 from the start (no
  entrypoint, no gosu), so the host directories must belong to UID 1000 (`backups/` and `icons/` ship a
  `.gitkeep` so a clone has them; Docker would create missing ones as root).
- A file path built from request data goes through `helpers.path_inside()`; validate names with
  `re.fullmatch` (`$` also matches before a trailing newline).
- The image has `mariadb` / `mariadb-dump` (the `mysql*` names don't exist on trixie). The DB password
  goes via `MYSQL_PWD`, never the command line; restores run `mariadb --sandbox`; tar extraction uses
  `filter='data'` and only `dump.sql` + `receipts/`.

**E2E suite** (`e2e/tests`, Playwright projects `setup` → `app` → `global` → `usecases`)
- No login, but global settings: specs that change language, timezone, separators, site admin, SMTP,
  templates, icons, auto-collect or backups (restore replaces the whole DB) live in `e2e/tests/global/`
  (one at a time, after `app`) and put the baseline back (`GENERAL` in `fixtures.ts`). Everything else
  owns its data: users and descriptions with `uid()`, month views in `app.freeMonth()` (2040-2099).
- The stack runs with `BEHIND_PROXY=1` and every test sends its own `X-Forwarded-For`, so the
  per-client rate limits (10 users/min, 30 transactions/min) never couple two tests.
- Mail goes to Mailpit (compose profile `mail`, host `mailpit:1025`, API on `PORT_BASE+5`); a page
  error, console error or 5xx fails any test (`guard` fixture; `guard.allow()` for expected ones).
- `tests/usecases/` (COVERAGE.c.md) follows each hand-over to the next person: everyone in their own
  browser (`person()`, own client address), mail read at the address (`openMail`), the spec posts
  nothing (`given` in its `lib.ts` does); each starts from and restores the baseline, so
  `scripts/e2e.sh tests/usecases --no-deps` runs them alone. The hygiene scan pins it.
- New UI text: update COVERAGE.md and add the row's test (`tests/test_lists_agree.py` checks its route rows
  and counts). `repeat.spec.ts` does each action twice in a row.
- A step a person would not take (sleep, force, synthetic event, retry loop, click-then-leave) is a product
  finding: `tests/test_test_hygiene.py` fails on it; a kept use goes on its allowlist with a reason.
  `cd e2e && npm run typecheck && npm run lint && npm run format:check` runs in CI (tsc 7; ESLint strict +
  stylistic type-checked, no floating promises, older findings parked in `eslint-suppressions.json`; Prettier).

**Docs tour and fleet**
- Never test against a checkout's plain `docker compose up`: it uses `./data/db` and the project
  name `bank-of-tina`. The tour uses `docker-compose.e2e.yml` (named volumes, own container names) under
  `COMPOSE_PROJECT_NAME=bank-of-tina_docs`; the scripts accept only `*_e2e`/`*_docs` project names and never read the checkout's `.env`. Port block on the fleet VM:
  24100 (`PORT_BASE=24100`).
- The tour seeds through the web forms (`e2e/docs/seed.ts`) with fixed dates; screenshot names are
  stable once committed. bank-of-tina keeps a FULL screenshot set in both languages (`x.png` and
  `x.de.png`), embedded in the manuals (`docs/manual.de.md`, `docs/manual.md`) and in
  `docs/screenshots/README.md`.
  Budget: ≤400 KB per PNG and ≤6 MB for the folder after `oxipng -o 4 --strip safe` - that is why
  long tabs are clipped above a section and only the History chart tab is shot. Crop, never lower DPR.

## Architecture

```
extensions.py  → flask_babel, flask_sqlalchemy, flask_wtf, flask_migrate, flask_limiter, apscheduler
config.py      → THEMES, TEMPLATE_DEFAULTS(_DE), CURRENCIES, CRON_DAYS, BACKUP_DIR, db_env()
models.py      → extensions
helpers.py     → extensions, models, config                  (money, time, settings, receipts, icons)
email_service  → extensions, models, helpers                 (build_* emails, Mailer, send_all_emails, unsubscribe tokens)
backup_service → extensions, models, helpers, config         (run_backup/run_restore, chunked upload)
scheduler_jobs → extensions, models, helpers, email_service, backup_service
routes/        → main_bp (dashboard, users, transactions, search, receipts, PWA, /offline, /health, /unsubscribe),
                 settings_bp (all settings tabs, common items, templates, icons, backups),
                 analytics_bp (/analytics page + /analytics/data JSON)
app.py         → assembly point: config, extensions, blueprints, filters, CSP, startup migration, scheduler
```

**Schema**: Flask-Migrate. On startup `app.py` stamps an existing pre-Alembic DB at head, otherwise runs
`upgrade()`; it retries the DB connection 5 times with backoff. `env.py` uses `render_as_batch=True`.

**Settings**: key/value rows in `Setting` (`get_setting(key, default)`, `set_setting(key, value,
commit=True)`). `get_setting` reads the whole table once per request into `g.settings`
(`set_setting`/`delete_setting` drop it; a restore must too). Defaults live at the call sites; the full list with defaults is the `cfg` dict in
`routes/settings.py:settings()`. The page remembers its tab in `sessionStorage`; `?tab=<name>` wins.

**Balances**: `from_user` pays (expense debtor, withdrawal), `to_user` receives (expense buyer, deposit).
An expense creates one transaction per debtor (the buyer's own items are not recorded), all sharing the
receipt. The site admin (`site_admin_id`) is the "bank": hidden from the dashboard table and from the
admin summary, but present everywhere else; even when inactive it still gets the admin summary and the
backup status mail (owner decision). A new transaction takes active members only; edit takes any.

**Scheduler**: one `BackgroundScheduler`, jobs `email_job`, `common_job` (auto-collect), `backup_job`;
`misfire_grace_time=3600`, `coalesce=True`. `_restore_schedule(app)` re-creates them at startup and
skips a job with broken settings; `reschedule_all(app)` after a timezone change or restore.

**Email**: `Mailer` keeps one SMTP connection per run (STARTTLS / SSL / none, port 465 always SSL,
certificates always verified, 30 s timeout, EHLO = the `smtp_ehlo_name` setting or the From domain),
reconnects once, fails the rest of the run fast on connect/TLS/login errors. Every message gets a
text/plain part (`plain_text`), Message-ID/Date and `Auto-Submitted`; a placeholder From (`example.com`,
`.local`, dotless) is refused. With the `app_url` setting (Settings → Email, Site URL) the weekly mail
carries `List-Unsubscribe`(+`-Post`) and a footer link to `/unsubscribe/<token>` (itsdangerous, salt
`unsubscribe`, `[id, email]`: dies with an email change): GET asks, POST (CSRF-exempt, RFC 8058
one-click) clears `email_opt_in`. Both settings live only in the DB, never in `.env`.
Failures always go to `EmailLog`, successes only with `email_debug`. Placeholder values are
HTML-escaped; template text is admin-authored HTML. The backup status email is sent after
*scheduled* backups only.

**Backup/restore**: `bot_backup_YYYY_MM_DD_HH-mm-ss.tar.gz` (mode 0600, `-N` suffix instead of
overwriting) with `dump.sql`, `receipts/`, `.env` (kept on purpose, owner decision: the docs say a
backup must be kept like the secrets). Restore makes a safety backup first, restores the DB,
only then replaces receipts; the route then runs `upgrade()` and `reschedule_all()`. Uploads come in
5 MB chunks (max 400 = 2 GB); `MAX_CONTENT_LENGTH` is 10 MB per request.

**Analytics**: balance history starts from the stored balances and reverses every transaction after
local day T; weekly samples up to 90 days, monthly beyond.

## Tests

`tests/conftest.py`: session-scoped `app` (SQLite in-memory, or `TEST_DATABASE_URL`: CI's `test-mariadb` job
runs the suite on the compose MariaDB pin, READ COMMITTED; uploads in a tmp dir), autouse `clean_db`
empties all tables, removes scheduler jobs and sets `language='en'` (tests see English msgids).
`backup_dir` points `BACKUP_DIR`/`UPLOAD_FOLDER` at tmp dirs; tests mock `subprocess.run` / `smtplib`.
- CSRF is off; the limiter is switched off with `limiter.enabled = False` (`RATELIMIT_ENABLED` is only
  read in `init_app`, which already ran at import). `test_route_walk.py` turns both on to walk every rule of
  `app.url_map` (CSRF per POST, no error per GET, the pinned rate limits); `test_visibility_people.py` is the
  member-kind x way-in table.
- Test requests share the test's app context (and `g`, session): Flask-Babel caches the locale on
  `g._flask_babel.babel_locale` - clear it when switching languages mid-test; set `timezone` before the
  first request.

## More

- `docs/manual.de.md` / `docs/manual.md` - user manual: tasks, settings tabs, operations, troubleshooting.
- `docs/history.md` - why things are the way they are (refactors, past bugs).
- `docs/screenshots/README.md` - screenshot gallery (doubles as the screen manual).
- `e2e/docs/` - the docs tour; `scripts/docs-screenshots.sh` - its single entry point.
- `e2e/tests/` + `e2e/COVERAGE.md` (+ `COVERAGE.c.md`, the hand-overs) - the e2e suite and its inventory; `scripts/e2e.sh` - its entry point.

"""Values kept in two places agree: each test reads both sides.

The server's list and the page's copy (a select's options, a file input's
accept, a script's constant, the e2e inventory) were kept in step by hand
(audit 2026-11-22). A change to one side now fails here, by name.
"""

from __future__ import annotations

import hashlib
import inspect
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "app" / "templates"


def _options(page: str, name: str) -> list[set[str]]:
    """The option values of every <select name=...> in a rendered page."""
    selects = re.findall(rf'<select[^>]*name="{name}"[^>]*>(.*?)</select>', page, re.S)
    assert selects, name
    return [set(re.findall(r'<option value="([^"]*)"', s)) for s in selects]


def test_schedule_days_and_mail_options_are_what_the_server_takes(app, client, make_user):
    from config import CRON_DAYS
    from routes.main import VALID_EMAIL_TX

    settings = client.get("/settings").text
    for name in ("schedule_day", "common_auto_day", "backup_day"):
        assert _options(settings, name) == [CRON_DAYS]
    assert _options(settings, "email_transactions") == [VALID_EMAIL_TX]
    with app.app_context():
        user_id = make_user().id
    assert _options(client.get(f"/user/{user_id}").text, "email_transactions") == [VALID_EMAIL_TX]


def test_receipt_inputs_accept_what_the_server_takes(app):
    from config import ALLOWED_EXTENSIONS

    for template in ("add_transaction.html", "edit_transaction.html"):
        (accept,) = re.findall(r'name="receipt"[^>]*accept="([^"]+)"', (TEMPLATES / template).read_text(), re.S)
        assert {ext.lstrip(".") for ext in accept.split(",")} == ALLOWED_EXTENSIONS, template
    # The receipt size the form names is the request limit.
    size = f"max {app.config['MAX_CONTENT_LENGTH'] // 1024**2} MB"
    assert size in (TEMPLATES / "add_transaction.html").read_text()


def test_backup_upload_chunks_fit_the_server_limits(app):
    from backup_service import MAX_UPLOAD_CHUNKS

    script = (TEMPLATES / "settings.html").read_text()
    (size,) = re.findall(r"const CHUNK_SIZE = ([\d *]+);", script)
    chunk = eval(size)  # noqa: S307 - digits and '*' only, from our own template
    assert chunk < app.config["MAX_CONTENT_LENGTH"]
    assert re.search(rf"if \(totalChunks > {MAX_UPLOAD_CHUNKS}\)", script)


def test_advanced_search_params_are_what_search_reads():
    from routes.main import search

    (listed,) = re.findall(r"var advancedParams = \[([^\]]*)\]", (TEMPLATES / "search.html").read_text())
    advanced = set(re.findall(r"'([^']+)'", listed))
    read = set(re.findall(r"""request\.args\.get\(['"]([^'"]+)['"]""", inspect.getsource(search)))
    assert advanced == read - {"q", "page"}


def test_the_service_worker_cache_is_renamed_when_the_offline_page_changes():
    # The worker caches /offline once per cache name: a changed page needs a new name.
    cache = re.search(r"const CACHE = '([^']+)'", (ROOT / "app" / "static" / "sw.js").read_text()).group(1)
    page = hashlib.sha256((TEMPLATES / "offline.html").read_bytes()).hexdigest()[:16]
    assert (cache, page) == ("bot-v3", "2d424d5fdd325b07"), "offline.html changed: bump CACHE in sw.js, then this pin"


def test_every_settings_tab_button_has_its_pane(client):
    page = client.get("/settings").text
    buttons = re.findall(r'id="tab-btn-([a-z-]+)"[^>]*aria-controls="tab-\1"', page)
    panes = re.findall(r'class="tab-pane[^"]*" id="tab-([a-z-]+)"', page)
    assert len(buttons) >= 6 and buttons == panes


def test_the_e2e_inventory_lists_every_route_and_counts_its_rows(app):
    # e2e/COVERAGE.md section 1 has one row per served rule (some split by form or method).
    text = (ROOT / "e2e" / "COVERAGE.md").read_text()
    section = text[text.index("## 1.") : text.index("## 2.")]
    rows = re.findall(r"^\| \d+ +\| `([^`]+)` +\|", section, re.M)
    served = {re.sub(r"<[^>]*>", "<>", r.rule) for r in app.url_map.iter_rules()}
    assert {re.sub(r"<[^>]*>", "<>", r) for r in rows} == served
    assert f"Every route ({len(served) - 1} rules + /static)" in text

    pattern = re.compile(r'<form|data-confirm=|confirm\(|alert\(|data-bs-toggle="(?:tab|modal|collapse|dropdown)"')
    lines = sum(bool(pattern.search(line)) for p in TEMPLATES.glob("*.html") for line in p.read_text().splitlines())
    assert f"in the templates ({lines} lines)" in text

    numbered = re.findall(r"^\| (\d+) +\|", text, re.M)
    assert numbered == [str(i) for i in range(1, len(numbered) + 1)], "rows numbered 1..n, each once"
    done, open_ = text.count("| ✅"), text.count("| ❌")
    assert f"**Items: {len(numbered)} · ✅ {done} · ❌ {open_}**" in text


def test_ci_tests_against_the_mariadb_that_compose_runs():
    def pins(path: str) -> list[str]:
        return re.findall(r"image: (mariadb:\S+)", (ROOT / path).read_text())

    compose = pins("docker-compose.yml")
    assert len(compose) == 1
    assert pins(".github/workflows/ci.yml") == compose

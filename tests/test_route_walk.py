"""Every route the app serves, called: CSRF on each POST, no 5xx on any GET, the rate limits.

There is no login, so the one person is the visitor; what guards the routes is
the CSRF token (a form from another site cannot post here) and, on five routes,
a per-client rate limit. Only 3 of the 32 POST routes were ever posted without
a token, and the e2e sweep called a hand list of GETs (audit 2026-11-22). This
walks app.url_map instead: a route added tomorrow is covered the day it lands.
"""

from __future__ import annotations

import io
import re
import tarfile

import pytest
from flask import url_for

from extensions import csrf, limiter

EXPIRED = "The form has expired. Please submit it again."
TOO_MANY = "Too many requests. Please wait and try again."
# The one-click unsubscribe POST of a mail client carries no token: the signed link is the credential.
CSRF_EXEMPT = {"main.unsubscribe"}
LIMITS = {
    "main.add_user": ("10 per 1 minute", None),
    "main.add_transaction": ("30 per 1 minute", ("post",)),
    "settings_bp.settings_send_now": ("5 per 1 minute", None),
    "settings_bp.settings_backup_create": ("5 per 1 minute", None),
    "settings_bp.backup_restore": ("3 per 1 minute", None),
}
BACKUP = "bot_backup_2026_01_01_00-00-00.tar.gz"


def _rules(app, method: str) -> list:
    return sorted(
        (r for r in app.url_map.iter_rules() if method in r.methods and r.endpoint != "static"),
        key=lambda r: (r.rule, r.endpoint),
    )


@pytest.fixture
def seeded(app, client, make_user, backup_dir, monkeypatch):
    """One of everything an id in a URL can point at; returns the URL argument values."""
    import backup_service
    from email_service import _unsubscribe_signer
    from extensions import db
    from helpers import set_setting
    from models import CommonBlacklist, CommonDescription, CommonItem, CommonPrice, ExpenseItem, Transaction

    monkeypatch.setattr(backup_service.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("no db")))
    buyer, debtor = make_user(), make_user()
    make_user(is_active=False)
    set_setting("site_admin_id", str(make_user().id))
    receipt = "2026/01/01/receipt.png"
    (backup_dir.parent / "uploads" / "2026" / "01" / "01").mkdir(parents=True)
    (backup_dir.parent / "uploads" / receipt).write_bytes(b"\x89PNG")
    tx = Transaction(
        description="Lunch",
        amount=4,
        from_user_id=debtor.id,
        to_user_id=buyer.id,
        transaction_type="expense",
        receipt_path=receipt,
    )
    db.session.add_all([tx, ExpenseItem(transaction=tx, item_name="Soup", price=4, buyer_id=buyer.id)])
    db.session.add_all(
        [
            CommonItem(id=7, name="Soup"),
            CommonDescription(id=7, value="Lunch"),
            CommonPrice(id=7, value=4),
            CommonBlacklist(id=7, type="item", value="Napkins"),
        ]
    )
    db.session.commit()
    with tarfile.open(backup_dir / BACKUP, "w:gz") as tar:
        info = tarfile.TarInfo("receipts/a.txt")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"a"))
    return {
        "user_id": debtor.id,
        "transaction_id": tx.id,
        "item_id": 7,
        "filename": BACKUP,
        "filepath": receipt,
        "token": _unsubscribe_signer().dumps([debtor.id, debtor.email]),
    }


def _url(app, rule, values) -> str:
    with app.test_request_context():
        return url_for(rule.endpoint, **{arg: values[arg] for arg in rule.arguments})


def _flashes(client) -> list[str]:
    with client.session_transaction() as session:
        return [message for _category, message in session.pop("_flashes", [])]


def _row_counts() -> dict[str, int]:
    from extensions import db

    return {
        t.name: db.session.execute(db.select(db.func.count()).select_from(t)).scalar()
        for t in db.metadata.sorted_tables
    }


def test_the_walk_sees_the_app(app):
    # Vacuity: an empty url_map would pass every walk below.
    assert len(_rules(app, "POST")) >= 33
    assert len(_rules(app, "GET")) >= 23
    exempt = {
        r.endpoint
        for r in _rules(app, "POST")
        if f"{app.view_functions[r.endpoint].__module__}.{app.view_functions[r.endpoint].__name__}"
        in csrf._exempt_views
    }
    assert exempt == CSRF_EXEMPT


def test_every_post_refuses_a_form_without_its_token_and_takes_one_with_it(app, client, seeded, monkeypatch):
    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", True)
    with app.app_context():
        before = _row_counts()
        refused, let_through = [], []
        for rule in _rules(app, "POST"):
            if rule.endpoint in CSRF_EXEMPT:
                continue
            r = client.post(_url(app, rule, seeded), data={"name": "x", "value": "x"})
            refused.append((rule.endpoint, r.status_code, r.headers.get("Location"), EXPIRED in _flashes(client)))
        assert refused == [
            (rule.endpoint, 302, "/", True) for rule in _rules(app, "POST") if rule.endpoint not in CSRF_EXEMPT
        ]
        assert _row_counts() == before

        # The same forms with the token: past the check (and no 5xx on an almost empty form).
        token = re.search(r'name="csrf-token" content="([^"]+)"', client.get("/search").text).group(1)
        for rule in _rules(app, "POST"):
            r = client.post(_url(app, rule, seeded), data={"csrf_token": token})
            if r.status_code >= 500 or EXPIRED in _flashes(client):
                let_through.append(f"{rule.endpoint} -> {r.status_code}")
        assert let_through == []


def test_every_get_answers_without_a_server_error(app, client, seeded):
    with app.app_context():
        answers = {rule.endpoint: client.get(_url(app, rule, seeded)).status_code for rule in _rules(app, "GET")}
    assert {e: s for e, s in answers.items() if s >= 500} == {}


def test_rate_limits_as_declared_and_as_met(app, client, seeded, monkeypatch):
    import routes.settings as settings_routes

    declared = {}
    for endpoint in {r.endpoint for r in app.url_map.iter_rules()}:
        view = app.view_functions[endpoint]
        key = f"{view.__module__}.{view.__name__}"
        for k, groups in limiter.limit_manager._decorated_limits.items():
            if k in (key, f"{key}.{view.__name__}"):
                declared[endpoint] = [(str(lim.limit), lim.methods) for group in groups for lim in group][0]
    assert declared == LIMITS

    monkeypatch.setattr(settings_routes, "run_backup", lambda: (False, "no db"))
    monkeypatch.setattr(limiter, "enabled", True)
    limiter.reset()
    try:
        with app.app_context():
            for endpoint, (limit, _methods) in LIMITS.items():
                n = int(limit.split()[0])
                (rule,) = [r for r in _rules(app, "POST") if r.endpoint == endpoint]
                url = _url(app, rule, seeded)
                answers = []
                for _ in range(n + 1):
                    client.post(url, data={})
                    answers.append(TOO_MANY in _flashes(client))
                assert answers == [False] * n + [True], endpoint
            # The add form's limit counts posts only: the page itself still opens.
            assert {client.get("/transaction/add").status_code for _ in range(31)} == {200}
    finally:
        limiter.reset()


@pytest.mark.parametrize(
    "path", ["/receipt/../conftest.py", "/receipt/..%2F..%2Fapp%2Fconfig.py", "/receipt/%2e%2e/%2e%2e/etc/passwd"]
)
def test_receipt_paths_stay_in_the_upload_folder(client, seeded, path):
    assert client.get(f"/receipt/{seeded['filepath']}").status_code == 200
    assert client.get(path).status_code == 404

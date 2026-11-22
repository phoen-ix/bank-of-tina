"""Who shows up where: each kind of member x each way in.

There is no login, but members are not all alike: an inactive member and the
site admin (the "bank") are left out of some places and not others, an
opted-out member gets no weekly mail, and a changed address ends the old
unsubscribe link. Those rules live in seven different queries (index,
add form, search, charts, weekly mail, admin summary, unsubscribe); until
2026-11-22 only the dashboard and the add form were checked, and the mails not
at all. One table, read from what each way in answers.

Owner decision (2026-11-22): a new transaction may not name an inactive member,
editing one that already names them stays possible.
"""

from __future__ import annotations

import pytest

WAYS = (
    'dashboard',
    'add form',
    'search',
    'charts',
    'weekly mail',
    'admin summary',
    'old unsubscribe link',
    'new transaction',
    'edit old transaction',
)
Y, N = True, False
EXPECTED = {
    'active': (Y, Y, Y, Y, Y, Y, Y, Y, Y),
    'inactive': (N, N, N, N, N, N, Y, N, Y),
    'site admin': (N, Y, Y, Y, Y, N, Y, Y, Y),
    'inactive site admin': (N, N, N, N, N, N, Y, N, Y),
    'opted out': (Y, Y, Y, Y, N, Y, Y, Y, Y),
    'email changed': (Y, Y, Y, Y, Y, Y, N, Y, Y),
}


@pytest.fixture
def seen(app, client, make_user, monkeypatch):
    """seen(admin) -> {person: tuple of WAYS}, with `admin` ('site admin' or 'inactive site admin') as site admin."""
    from email_service import Mailer, _unsubscribe_signer
    from extensions import db
    from helpers import set_setting
    from models import Transaction

    people = {
        'active': make_user(name='Ann'),
        'inactive': make_user(name='Ivo', is_active=False),
        'site admin': make_user(name='Ada'),
        'inactive site admin': make_user(name='Ida', is_active=False),
        'opted out': make_user(name='Otto', email_opt_in=False),
        'email changed': make_user(name='Eve', email='eve@old.example'),
    }
    links = {p: _unsubscribe_signer().dumps([u.id, u.email]) for p, u in people.items()}
    eve = people['email changed']
    client.post(
        f'/user/{eve.id}/edit',
        data={'name': 'Eve', 'email': 'eve@new.example', 'created_at': '2026-01-01', 'email_opt_in': '1'},
    )
    set_setting('admin_summary_email', '1')
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(
        Mailer, 'send', lambda self, to, name, subject, body, headers=None: sent.append((to, body)) or (True, None)
    )

    def look(admin: str) -> dict[str, tuple[bool, ...]]:
        set_setting('site_admin_id', str(people[admin].id))
        pages = {
            way: client.get(path).text
            for way, path in (('dashboard', '/'), ('add form', '/transaction/add'), ('search', '/search'))
        }
        charted = {b['name'] for b in client.get('/analytics/data').json['balances']}
        sent.clear()
        client.post('/settings/send-now')
        # Whether an INACTIVE site admin should still get the summary is not settled (it does): not checked.
        summaries = [body for _to, body in sent if 'All Active Users' in body]
        mailed = {to for to, body in sent if 'All Active Users' not in body}
        rows = summaries[0] if summaries else ''

        def books(u) -> bool:
            before = db.session.execute(db.select(db.func.count()).select_from(Transaction)).scalar()
            client.post('/transaction/add', data={'transaction_type': 'deposit', 'user_id': str(u.id), 'amount': '1'})
            return db.session.execute(db.select(db.func.count()).select_from(Transaction)).scalar() > before

        def edits(u) -> bool:
            # Booked while they were still active.
            old = Transaction(description='old', amount=1, transaction_type='deposit', to_user_id=u.id)
            db.session.add(old)
            db.session.commit()
            client.post(
                f'/transaction/{old.id}/edit', data={'to_user_id': str(u.id), 'amount': '2', 'description': 'old'}
            )
            return old.amount == 2

        table = {}
        for person, u in people.items():
            table[person] = (
                f'href="/user/{u.id}"' in pages['dashboard'],
                f'<option value="{u.id}"' in pages['add form'],
                f'<option value="{u.id}"' in pages['search'],
                u.name in charted,
                u.email in mailed,
                f'>{u.name}</td>' in rows,
                client.get(f'/unsubscribe/{links[person]}').status_code == 200,
                books(u),
                edits(u),
            )
        return table

    return look


def test_who_shows_up_where(app, seen):
    with app.app_context():
        with_admin = seen('site admin')
        with_inactive_admin = seen('inactive site admin')
    assert {p: with_admin[p] for p in EXPECTED if p != 'inactive site admin'} == {
        p: row for p, row in EXPECTED.items() if p != 'inactive site admin'
    }
    assert with_inactive_admin['inactive site admin'] == EXPECTED['inactive site admin']
    # Ada as an ordinary member once Ida holds the role.
    assert with_inactive_admin['site admin'] == EXPECTED['active']

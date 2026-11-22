import os
from decimal import Decimal

import pytest


def test_settings_page_loads(client, app):
    response = client.get('/settings')
    assert response.status_code == 200
    html = response.data.decode()
    for tab in ('general', 'email', 'common-items', 'backup', 'templates', 'users'):
        assert f'id="tab-{tab}"' in html


def test_general_update(client, app):
    with app.app_context():
        response = client.post(
            '/settings/general',
            data={
                'default_item_rows': '5',
                'recent_transactions_count': '10',
                'timezone': 'UTC',
                'decimal_separator': ',',
                'currency_symbol': '$',
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from helpers import get_setting

        assert get_setting('decimal_separator') == ','
        assert get_setting('currency_symbol') == '$'
        assert get_setting('default_item_rows') == '5'
        assert get_setting('recent_transactions_count') == '10'


def test_email_update(client, app):
    with app.app_context():
        response = client.post(
            '/settings/email',
            data={
                'smtp_server': 'smtp.test.com',
                'smtp_port': '465',
                'smtp_username': 'user@test.com',
                'from_email': 'from@test.com',
                'from_name': 'Test Bank',
                'smtp_ehlo_name': 'mx.test.com',
                'app_url': 'https://tina.test.com',
                'email_enabled': '1',
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from helpers import get_setting

        assert get_setting('smtp_server') == 'smtp.test.com'
        assert get_setting('smtp_port') == '465'
        assert get_setting('smtp_ehlo_name') == 'mx.test.com'
        assert get_setting('app_url') == 'https://tina.test.com'


@pytest.mark.parametrize(
    'field, value',
    [
        ('smtp_ehlo_name', 'mx.test.com\r\nRSET'),
        ('app_url', 'tina.test.com'),
        ('app_url', 'https://tina.test.com>\r\nBcc: x'),
    ],
)
def test_email_update_rejects_bad_ehlo_name_and_site_url(client, app, field, value):
    with app.app_context():
        response = client.post('/settings/email', data={'smtp_port': '587', field: value}, follow_redirects=True)
        assert response.status_code == 200

        from helpers import get_setting

        assert get_setting(field) is None and get_setting('smtp_port') is None


def test_common_item_add_delete(client, app):
    with app.app_context():
        response = client.post(
            '/settings/common-items/add',
            data={
                'name': 'TestItem',
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from extensions import db
        from models import CommonItem

        item = db.session.execute(db.select(CommonItem).filter_by(name='TestItem')).scalar()
        assert item is not None

        response = client.post(f'/settings/common-items/{item.id}/delete', follow_redirects=True)
        assert response.status_code == 200
        assert db.session.execute(db.select(CommonItem).filter_by(name='TestItem')).scalar() is None


def test_common_description_add_delete(client, app):
    with app.app_context():
        response = client.post(
            '/settings/common-descriptions/add',
            data={
                'value': 'Weekly Lunch',
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from extensions import db
        from models import CommonDescription

        item = db.session.execute(db.select(CommonDescription).filter_by(value='Weekly Lunch')).scalar()
        assert item is not None

        response = client.post(f'/settings/common-descriptions/{item.id}/delete', follow_redirects=True)
        assert response.status_code == 200
        assert db.session.execute(db.select(CommonDescription).filter_by(value='Weekly Lunch')).scalar() is None


def test_common_price_add_delete(client, app):
    with app.app_context():
        response = client.post(
            '/settings/common-prices/add',
            data={
                'value': '12.50',
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from extensions import db
        from models import CommonPrice

        item = db.session.execute(db.select(CommonPrice).filter_by(value=Decimal('12.50'))).scalar()
        assert item is not None

        response = client.post(f'/settings/common-prices/{item.id}/delete', follow_redirects=True)
        assert response.status_code == 200
        assert db.session.get(CommonPrice, item.id) is None


def test_common_blacklist_add_delete(client, app):
    with app.app_context():
        response = client.post(
            '/settings/common-blacklist/add',
            data={
                'type': 'item',
                'value': 'BadItem',
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from extensions import db
        from models import CommonBlacklist

        item = db.session.execute(db.select(CommonBlacklist).filter_by(type='item', value='BadItem')).scalar()
        assert item is not None

        response = client.post(f'/settings/common-blacklist/{item.id}/delete', follow_redirects=True)
        assert response.status_code == 200
        assert db.session.get(CommonBlacklist, item.id) is None


def test_template_color_update(client, app):
    with app.app_context():
        response = client.post(
            '/settings/templates',
            data={
                'color_navbar': '#ff0000',
                'color_email_grad_start': '#00ff00',
                'color_email_grad_end': '#0000ff',
                'color_balance_positive': '#aabbcc',
                'color_balance_negative': '#ccbbaa',
                'tpl_email_subject': 'Test Subject [Date]',
                'tpl_email_greeting': 'Hello [Name]',
                'tpl_email_intro': 'Intro',
                'tpl_email_footer1': 'Footer 1',
                'tpl_email_footer2': 'Footer 2',
                'tpl_admin_subject': 'Admin Subject',
                'tpl_admin_intro': 'Admin Intro',
                'tpl_admin_footer': 'Admin Footer',
                'tpl_backup_subject': 'Backup',
                'tpl_backup_footer': 'Backup Footer',
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from helpers import get_setting

        assert get_setting('color_navbar') == '#ff0000'


def test_template_reset(client, app):
    with app.app_context():
        from config import TEMPLATE_DEFAULTS
        from helpers import get_tpl, set_setting

        # Language is 'en' in tests (set by clean_db fixture)
        set_setting('tpl_email_subject_en', 'Modified Subject')

        response = client.post('/settings/templates/reset', follow_redirects=True)
        assert response.status_code == 200

        assert get_tpl('tpl_email_subject') == TEMPLATE_DEFAULTS['tpl_email_subject']


def test_schedule_update(client, app):
    with app.app_context():
        response = client.post(
            '/settings/schedule',
            data={
                'schedule_enabled': '1',
                'schedule_day': 'fri',
                'schedule_hour': '14',
                'schedule_minute': '30',
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from helpers import get_setting

        assert get_setting('schedule_day') == 'fri'
        assert get_setting('schedule_hour') == '14'
        assert get_setting('schedule_minute') == '30'


def test_send_now(client, app):
    with app.app_context():
        from helpers import set_setting

        set_setting('email_enabled', '1')
        response = client.post('/settings/send-now', follow_redirects=True)
        assert response.status_code == 200
        # No SMTP configured and no users: nothing sent, nothing failed.
        assert b'0 email(s) sent, 0 failed.' in response.data


def test_common_toggle(client, app):
    with app.app_context():
        response = client.post(
            '/settings/common',
            data={
                'common_enabled': '1',
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from helpers import get_setting

        assert get_setting('common_enabled') == '1'

        response = client.post('/settings/common', data={}, follow_redirects=True)
        assert response.status_code == 200
        assert get_setting('common_enabled') == '0'


def test_api_common_items(client, app):
    with app.app_context():
        from extensions import db
        from helpers import set_setting
        from models import CommonItem

        set_setting('common_enabled', '1')
        db.session.add(CommonItem(name='Salad'))
        db.session.commit()

        response = client.get('/api/common-items')
        assert response.status_code == 200
        data = response.get_json()
        assert any(i['name'] == 'Salad' for i in data)


def test_api_common_items_disabled(client, app):
    with app.app_context():
        from helpers import set_setting

        set_setting('common_enabled', '0')

        response = client.get('/api/common-items')
        assert response.status_code == 200
        assert response.get_json() == []


def test_backup_create_reports_failure(client, app, backup_dir, monkeypatch):
    """A failing dump is reported to the user and leaves no archive behind."""
    import subprocess

    import backup_service

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 2, stderr=b'Access denied')

    monkeypatch.setattr(backup_service.subprocess, 'run', fake_run)

    with app.app_context():
        response = client.post('/settings/backup/create', follow_redirects=True)
        assert response.status_code == 200
        assert b'Access denied' in response.data
        assert not [f for f in os.listdir(backup_dir) if f.endswith('.tar.gz')]


def test_settings_load_once_per_request(app, client, make_user):
    from sqlalchemy import event

    from extensions import db
    from helpers import get_setting, set_setting

    with app.app_context():
        for i in range(5):
            make_user(name=f'S{i}', balance=Decimal('1.5'))
    stmts = []
    listener = lambda *a: stmts.append(a[2])  # noqa: E731
    event.listen(db.engine, 'before_cursor_execute', listener)
    try:
        assert client.get('/').status_code == 200
    finally:
        event.remove(db.engine, 'before_cursor_execute', listener)
    assert sum('FROM setting' in s for s in stmts) == 1
    # A write is visible to the next read in the same request.
    with app.test_request_context():
        get_setting('currency_symbol')
        set_setting('currency_symbol', '$')
        assert get_setting('currency_symbol') == '$'


def test_out_of_range_numbers_are_clamped(client, app):
    # The forms' min/max stop a person; a crafted post is clamped by the server.
    with app.app_context():
        from helpers import get_setting

        def stored(*keys):
            return [get_setting(k) for k in keys]

        client.post('/settings/general', data={'default_item_rows': '99', 'recent_transactions_count': '-5'})
        assert stored('default_item_rows', 'recent_transactions_count') == ['20', '0']
        client.post('/settings/schedule', data={'schedule_hour': '30', 'schedule_minute': '-1'})
        assert stored('schedule_hour', 'schedule_minute') == ['23', '0']
        client.post(
            '/settings/common-auto',
            data={
                'common_auto_hour': '-3',
                'common_auto_minute': '75',
                'common_items_threshold': '0',
                'common_descriptions_threshold': '-2',
                'common_prices_threshold': '0',
            },
        )
        assert stored(
            'common_auto_hour',
            'common_auto_minute',
            'common_items_threshold',
            'common_descriptions_threshold',
            'common_prices_threshold',
        ) == ['0', '59', '1', '1', '1']
        client.post('/settings/backup', data={'backup_keep': '0', 'backup_hour': '24', 'backup_minute': '60'})
        assert stored('backup_keep', 'backup_hour', 'backup_minute') == ['1', '23', '59']
        client.post('/settings/backup', data={'backup_keep': '999'})
        assert stored('backup_keep') == ['365']


def test_free_text_is_clipped_to_its_column(client, app):
    # SQLite stores any length; MariaDB's strict mode refuses an over-long value with a 500, which
    # CI's pytest-mariadb job (and the e2e suite) would show. Here: what is stored fits, and a second
    # add is no duplicate.
    with app.app_context():
        from extensions import db
        from helpers import get_setting
        from models import CommonBlacklist, CommonDescription, CommonItem

        long = 'x' * 600
        for _ in range(2):
            client.post('/settings/common-items/add', data={'name': long})
            client.post('/settings/common-descriptions/add', data={'value': long})
            client.post('/settings/common-blacklist/add', data={'type': 'item', 'value': long})
        assert db.session.execute(db.select(CommonItem.name)).scalars().all() == ['x' * 200]
        assert db.session.execute(db.select(CommonDescription.value)).scalars().all() == ['x' * 500]
        assert db.session.execute(db.select(CommonBlacklist.value)).scalars().all() == ['x' * 500]
        client.post('/settings/email', data={'smtp_port': '587', 'from_name': long})
        assert get_setting('from_name') == 'x' * 500


def test_text_fields_stop_at_their_column_length(client, app):
    # Each maxlength in settings.html is a copy of a column length.
    import re

    from models import CommonBlacklist, CommonDescription, CommonItem, Setting

    tags = re.findall(r'<input\b[^>]*>', client.get('/settings').data.decode())

    def maxlength(attr: str) -> int:
        (tag,) = [t for t in tags if attr in t]
        return int(re.search(r'maxlength="(\d+)"', tag).group(1))

    assert maxlength('placeholder="New item name"') == CommonItem.name.type.length
    assert maxlength('placeholder="New description"') == CommonDescription.value.type.length
    for kind in ('Item name', 'Description'):
        assert maxlength(f'placeholder="{kind} to blacklist"') == CommonBlacklist.value.type.length
    for field in (
        'smtp_server',
        'smtp_username',
        'smtp_password',
        'from_email',
        'from_name',
        'smtp_ehlo_name',
        'app_url',
    ):
        assert maxlength(f'name="{field}"') == Setting.value.type.length

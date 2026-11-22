import os
import sys

# Must set env vars BEFORE importing app
os.environ['FLASK_TESTING'] = '1'
os.environ['SECRET_KEY'] = 'test-key-not-for-production'
# SQLite in memory unless TEST_DATABASE_URL names a throwaway database (CI's MariaDB job): the
# suite empties every table. A test-only name, so an app's own DB URL in the shell is never used.
os.environ['SQLALCHEMY_DATABASE_URI'] = os.environ.get('TEST_DATABASE_URL', 'sqlite://')

# Add the app directory to sys.path so imports work
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))

import pytest
from sqlalchemy import Numeric, event

from app import app as _app
from extensions import db as _db


def _coerce_numeric_to_float(target, _context):
    """Simulate MariaDB/PyMySQL behavior: Numeric columns are returned as float.

    SQLite returns Decimal natively, which hides type mismatches that only
    surface in production with MariaDB.  This listener fires after every ORM
    load and converts every Numeric column value to float so that tests fail
    when code does ``Decimal + float`` or ``float += Decimal``.
    """
    mapper = type(target).__mapper__  # type: ignore[attr-defined]
    for col in mapper.columns:
        if isinstance(col.type, Numeric):
            val = getattr(target, col.key, None)
            if val is not None:
                setattr(target, col.key, float(val))


@pytest.fixture(scope='session')
def app(tmp_path_factory):
    """Create application for testing."""
    _app.config.update(
        {
            'TESTING': True,
            'WTF_CSRF_ENABLED': False,
            'UPLOAD_FOLDER': str(tmp_path_factory.mktemp('uploads')),
        }
    )
    # Flask-Limiter reads RATELIMIT_ENABLED in init_app(), which already ran at
    # import time; without this the suite trips the 30/minute limits.
    from extensions import limiter

    limiter.enabled = False
    with _app.app_context():
        if _db.engine.dialect.name == 'mysql':
            # In production every request and job has its own session. Here test requests share the
            # test's session, and a nested app context (a job, a setup step) commits on another
            # connection; under REPEATABLE READ the test's open snapshot would never see that.
            _db.engine.update_execution_options(isolation_level='READ COMMITTED')
        _db.create_all()
    # Simulate MariaDB/PyMySQL: coerce all Numeric columns to float on load
    event.listen(_db.Model, 'load', _coerce_numeric_to_float, propagate=True)
    yield _app


@pytest.fixture(autouse=True)
def clean_db(app):
    """Empty every table and drop scheduled jobs after each test."""
    from extensions import scheduler
    from helpers import set_setting

    with app.app_context():
        _db.create_all()
        set_setting('language', 'en')
        yield
        _db.session.rollback()
        for table in reversed(_db.metadata.sorted_tables):
            _db.session.execute(table.delete())
        _db.session.commit()
    scheduler.remove_all_jobs()


@pytest.fixture
def client(app):
    """A Flask test client."""
    return app.test_client()


@pytest.fixture
def make_user(app):
    """Factory fixture to create users quickly.

    Must be called inside a ``with app.app_context():`` block.
    """
    from decimal import Decimal

    from models import User

    _counter = [0]

    def _make(
        name=None, email=None, balance=Decimal('0'), is_active=True, email_opt_in=True, email_transactions='last3'
    ):
        _counter[0] += 1
        if name is None:
            name = f'User{_counter[0]}'
        if email is None:
            email = f'user{_counter[0]}@example.com'
        user = User(
            name=name,
            email=email,
            balance=balance,
            is_active=is_active,
            email_opt_in=email_opt_in,
            email_transactions=email_transactions,
        )
        _db.session.add(user)
        _db.session.commit()
        return user

    return _make


@pytest.fixture
def backup_dir(tmp_path, monkeypatch, app):
    """Point backups and uploads at temporary directories."""
    import backup_service
    import routes.settings as settings_routes

    backups = tmp_path / 'backups'
    uploads = tmp_path / 'uploads'
    backups.mkdir()
    uploads.mkdir()
    monkeypatch.setattr(backup_service, 'BACKUP_DIR', str(backups))
    monkeypatch.setattr(settings_routes, 'BACKUP_DIR', str(backups))
    monkeypatch.setitem(app.config, 'UPLOAD_FOLDER', str(uploads))
    return backups

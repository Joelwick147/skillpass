"""Tests run against a separate database named TEST_DATABASE_URL (it must end in `_test`).

The schema is created with Alembic at the start of the session. Each test runs inside a
transaction that is rolled back, so tests leave nothing behind and never touch dev data.

One-time setup, as the postgres superuser:
    CREATE DATABASE skillpass_test OWNER skillpass;
Then add to .env:
    TEST_DATABASE_URL=postgresql+psycopg://skillpass:<password>@localhost:5432/skillpass_test
"""
import os
from pathlib import Path

import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parent.parent
_test_url = os.environ.get("TEST_DATABASE_URL") or dotenv_values(ROOT / ".env").get("TEST_DATABASE_URL")

if not _test_url:
    pytest.exit("Set TEST_DATABASE_URL in .env (see tests/conftest.py).", returncode=2)
if not (make_url(_test_url).database or "").endswith("_test"):
    pytest.exit("TEST_DATABASE_URL must point at a database whose name ends in '_test'.", returncode=2)

# Must happen before the app is imported, so every module sees the test database.
os.environ["DATABASE_URL"] = _test_url
os.environ["ENVIRONMENT"] = "test"


@pytest.fixture(scope="session", autouse=True)
def _migrated_test_database():
    from alembic import command
    from alembic.config import Config

    from app.core.config import get_settings

    assert get_settings().database_url == _test_url
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session")
def engine():
    from app.core.config import get_settings

    eng = create_engine(get_settings().database_url)
    yield eng
    eng.dispose()


@pytest.fixture()
def db(engine):
    connection = engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
    yield session
    session.close()
    outer.rollback()
    connection.close()


@pytest.fixture()
def client(db):
    from fastapi.testclient import TestClient

    from app.db.session import get_db
    from app.main import app

    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()

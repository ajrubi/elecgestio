# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""MySQL integration fixtures.

Requires ELECGESTIO_TEST_ADMIN_URL, e.g. mysql+pymysql://root:<pwd>@127.0.0.1:3306/
(in CI: the ephemeral mysql:8.4 service). Tests are skipped when it is not set.
Only synthetic data is used; only local or CI databases are accepted
(ELECGESTIO_TEST_ALLOWED_HOSTS, default 127.0.0.1, localhost, ::1 and mysql).
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

API_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = API_DIR.parent
TEST_DB = "elecgestio_it"

ADMIN_URL = os.environ.get("ELECGESTIO_TEST_ADMIN_URL")
ALLOWED_HOSTS = {
    h.strip()
    for h in os.environ.get("ELECGESTIO_TEST_ALLOWED_HOSTS", "127.0.0.1,localhost,::1,mysql").split(",")
    if h.strip()
}
if ADMIN_URL and (make_url(ADMIN_URL).host or "127.0.0.1") not in ALLOWED_HOSTS:
    raise RuntimeError(
        "Integration tests only run against a local or CI database (ELECGESTIO_TEST_ALLOWED_HOSTS)"
    )

pytestmark = pytest.mark.mysql


def _alembic(*args: str) -> None:
    url = make_url(ADMIN_URL)
    env = {
        **os.environ,
        "DB_HOST": url.host or "127.0.0.1",
        "DB_PORT": str(url.port or 3306),
        "DB_USER": url.username or "root",
        "DB_PASSWORD": url.password or "",
        "DB_NAME": TEST_DB,
    }
    subprocess.run([sys.executable, "-m", "alembic", *args], cwd=API_DIR, env=env, check=True)


@pytest.fixture(scope="session")
def admin_engine():
    if not ADMIN_URL:
        pytest.skip("ELECGESTIO_TEST_ADMIN_URL not set")
    engine = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with engine.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB}"))
        c.execute(text(f"CREATE DATABASE {TEST_DB} CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"))
    _alembic("upgrade", "head")
    yield engine
    with engine.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB}"))
    engine.dispose()


@pytest.fixture(scope="session")
def db_url(admin_engine):
    return make_url(ADMIN_URL).set(database=TEST_DB)


@pytest.fixture
def conn(db_url):
    """Connection inside a transaction that is rolled back after each test."""
    engine = create_engine(db_url)
    with engine.connect() as c:
        trans = c.begin()
        try:
            yield c
        finally:
            trans.rollback()
    engine.dispose()


@pytest.fixture(scope="session")
def alembic_runner(admin_engine):
    return _alembic

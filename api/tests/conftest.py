# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
import os

import pytest

# Tests never read the developer's .env: everything is explicit.
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("APP_VERSION", "0.1.0-test")
# Synthetic, test-only secret (never used outside the test suite).
os.environ.setdefault("JWT_SECRET", "test-only-secret-0123456789abcdefghijklmnop")
# Fictitious login API (tests replace the HTTP transport; nothing is ever called).
os.environ.setdefault("LOGIN_API_URL", "https://login.example.org/login")


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from elecgestio_api.main import create_app

    with TestClient(create_app()) as c:
        yield c

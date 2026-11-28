import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))

from noir_agent.config import Settings
from noir_agent.factory import build_runner
from noir_agent.web.app import create_app

TEST_TOKEN = "example-unit-test-token-not-a-secret"


@pytest.fixture()
def settings():
    return Settings(token=TEST_TOKEN, secret_key="test-secret-key", provider="mock", stall_timeout_seconds=30)  # pragma: allowlist secret


@pytest.fixture()
def app(settings):
    application = create_app(settings, build_runner(settings))
    yield application
    application.extensions["noir_runner"].shutdown()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def logged_in(app):
    """A test client that has completed the login flow; returns (client, csrf_token)."""
    c = app.test_client()
    page = c.get("/login").get_data(as_text=True)
    marker = 'name="csrf_token" value="'
    token = page.split(marker, 1)[1].split('"', 1)[0]
    response = c.post("/login", data={"token": TEST_TOKEN, "csrf_token": token})
    assert response.status_code == 302
    with c.session_transaction() as sess:
        csrf = sess["csrf"]
    return c, csrf

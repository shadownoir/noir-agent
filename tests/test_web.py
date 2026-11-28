import re
import time
from pathlib import Path

import pytest

from conftest import TEST_TOKEN
from noir_agent.config import Settings
from noir_agent.factory import build_runner
from noir_agent.web.app import create_app

STATIC = Path(__file__).resolve().parents[1] / "noir_agent" / "web"


def wait_idle(client, headers, seconds=10):
    deadline = time.time() + seconds
    while time.time() < deadline:
        state = client.get("/api/state", headers=headers).get_json()
        if state["status"] != "running":
            return state
        time.sleep(0.05)
    raise AssertionError("run did not finish")


# ---- authentication ---------------------------------------------------------------------------
@pytest.mark.parametrize("path", ["/api/info", "/api/state", "/api/state?since=3"])
def test_api_requires_authentication(client, path):
    response = client.get(path)
    assert response.status_code == 401 and response.get_json() == {"error": "authentication required"}


@pytest.mark.parametrize("path", ["/api/run", "/api/cancel"])
def test_agent_control_endpoints_require_authentication(client, path):
    assert client.post(path, json={"task": "x"}).status_code == 401


def test_pages_redirect_to_login_and_healthz_is_open(client):
    response = client.get("/")
    assert response.status_code == 302 and "/login" in response.headers["Location"]
    assert client.get("/healthz").get_json()["status"] == "ok"
    assert client.get("/login").status_code == 200


def test_login_with_wrong_token_fails_and_is_rate_limited(client):
    page = client.get("/login").get_data(as_text=True)
    csrf = page.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
    for _ in range(5):
        assert client.post("/login", data={"token": "nope", "csrf_token": csrf}).status_code == 401
    blocked = client.post("/login", data={"token": TEST_TOKEN, "csrf_token": csrf})
    assert blocked.status_code == 429  # even the right token is refused while blocked


def test_login_requires_csrf_token(client):
    client.get("/login")
    assert client.post("/login", data={"token": TEST_TOKEN}).status_code == 403
    assert client.post("/login", data={"token": TEST_TOKEN, "csrf_token": "forged"}).status_code == 403


def test_login_then_logout(logged_in):
    client, csrf = logged_in
    assert client.get("/").status_code == 200
    assert client.get("/api/info").status_code == 200
    assert client.post("/logout").status_code == 403  # logout is CSRF protected too
    assert client.post("/logout", data={"csrf_token": csrf}).status_code == 302
    assert client.get("/api/info").status_code == 401


def test_bearer_token_works_for_scripts_without_csrf(client):
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}
    assert client.get("/api/info", headers=headers).status_code == 200
    assert client.post("/api/run", json={"task": "Summarise the market"}, headers=headers).status_code == 202
    wait_idle(client, headers)
    assert client.get("/api/info", headers={"Authorization": "Bearer wrong-token"}).status_code == 401
    assert client.get("/api/info", headers={"Authorization": f"Basic {TEST_TOKEN}"}).status_code == 401


# ---- CSRF ---------------------------------------------------------------------------------------
def test_state_changing_routes_require_a_csrf_token_for_cookie_sessions(logged_in):
    client, csrf = logged_in
    assert client.post("/api/run", json={"task": "Summarise the market"}).status_code == 403
    assert client.post("/api/cancel").status_code == 403
    assert client.post("/api/run", json={"task": "x"}, headers={"X-CSRF-Token": "forged"}).status_code == 403
    ok = client.post("/api/run", json={"task": "Summarise the market"}, headers={"X-CSRF-Token": csrf})
    assert ok.status_code == 202
    wait_idle(client, {"X-CSRF-Token": csrf})


def test_cross_origin_form_post_without_token_is_rejected(logged_in):
    client, _ = logged_in
    forged = client.post("/api/run", data={"task": "x"}, headers={"Origin": "https://evil.example"})
    assert forged.status_code == 403


# ---- input validation ---------------------------------------------------------------------------
@pytest.mark.parametrize("payload", [{}, {"task": ""}, {"task": "   "}, {"task": 5}, {"task": ["a"]}, {"task": "x" * 1001}, "text", None])
def test_run_rejects_invalid_tasks(logged_in, payload):
    client, csrf = logged_in
    response = client.post("/api/run", json=payload, headers={"X-CSRF-Token": csrf})
    assert response.status_code == 400


def test_control_characters_are_stripped_from_tasks(logged_in):
    client, csrf = logged_in
    headers = {"X-CSRF-Token": csrf}
    client.post("/api/run", json={"task": "Scan\x00 the\x07 market"}, headers=headers)
    state = wait_idle(client, headers)
    assert state["task"] == "Scan the market"


def test_second_run_while_busy_is_rejected(app, settings):
    from noir_agent.providers.mock import MockProvider

    runner = build_runner(settings, MockProvider(delay=1.5))
    busy_app = create_app(settings, runner)
    client = busy_app.test_client()
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}
    assert client.post("/api/run", json={"task": "first"}, headers=headers).status_code == 202
    assert client.post("/api/run", json={"task": "second"}, headers=headers).status_code == 409
    assert client.post("/api/cancel", headers=headers).get_json() == {"cancelled": True}
    wait_idle(client, headers)
    runner.shutdown()


def test_invalid_since_parameter(client):
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}
    assert client.get("/api/state?since=abc", headers=headers).status_code == 400


# ---- XSS ----------------------------------------------------------------------------------------
def test_user_input_is_never_rendered_into_html_by_the_server(logged_in):
    client, csrf = logged_in
    payload = '<img src=x onerror=alert(1)><script>alert(2)</script>'
    headers = {"X-CSRF-Token": csrf}
    client.post("/api/run", json={"task": payload}, headers=headers)
    wait_idle(client, headers)
    for path in ("/", "/login"):
        assert payload not in client.get(path).get_data(as_text=True)
    state = client.get("/api/state", headers=headers)
    assert state.mimetype == "application/json"  # JSON, not HTML, so it cannot execute


def test_login_error_page_does_not_reflect_input(client):
    page = client.get("/login").get_data(as_text=True)
    csrf = page.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
    response = client.post("/login", data={"token": "<script>alert(1)</script>", "csrf_token": csrf})
    assert b"<script>alert(1)</script>" not in response.data


def test_frontend_renders_agent_output_with_textcontent_only():
    js = (STATIC / "static" / "app.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "document.write" not in js and "eval(" not in js
    assert "textContent" in js


def test_templates_have_no_inline_script_or_style(client):
    for template in (STATIC / "templates").glob("*.html"):
        html = template.read_text(encoding="utf-8")
        assert not re.search(r"<script(?![^>]*\bsrc=)", html), template.name
        assert "<style" not in html and 'style="' not in html and "onclick=" not in html, template.name
        assert "http://" not in html and "https://" not in html, f"{template.name} loads external resources"


# ---- headers, host check, limits, errors ----------------------------------------------------------
def test_security_headers_and_csp(client):
    response = client.get("/login")
    csp = response.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "unsafe-inline" not in csp and "unsafe-eval" not in csp and "frame-ancestors 'none'" in csp
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"
    assert "Server" not in response.headers or "Werkzeug" not in response.headers.get("X-Powered-By", "")


def test_session_cookie_flags(client):
    cookie = client.get("/login").headers.get("Set-Cookie", "")
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie


def test_unexpected_host_header_is_rejected(client):
    assert client.get("/healthz", headers={"Host": "evil.example"}).status_code == 400
    assert client.get("/healthz", headers={"Host": "localhost:5050"}).status_code == 200
    assert client.get("/healthz", headers={"Host": "127.0.0.1:5050"}).status_code == 200


def test_oversized_request_is_rejected(client):
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}
    response = client.post("/api/run", data="x" * 50_000, headers={**headers, "Content-Type": "application/json"})
    assert response.status_code == 413 and response.get_json() == {"error": "request too large"}


def test_errors_are_generic_json(client):
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}
    assert client.get("/nope", headers=headers).get_json() == {"error": "not found"}
    assert client.put("/api/state", headers=headers).get_json() == {"error": "method not allowed"}


def test_internal_errors_never_leak_details(app):
    class Boom:
        running = False

        def snapshot(self, since=0):
            raise RuntimeError("database password is hunter2 at /srv/app/secret.py")

    app.extensions["noir_runner"].state = Boom()
    response = app.test_client().get("/api/state", headers={"Authorization": f"Bearer {TEST_TOKEN}"})
    assert response.status_code == 500
    assert response.get_json() == {"error": "internal error"}
    assert b"hunter2" not in response.data and b"secret.py" not in response.data


def test_api_rate_limit(app):
    client = app.test_client()
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}
    codes = [client.get("/api/info", headers=headers).status_code for _ in range(250)]
    assert 429 in codes and codes[0] == 200


def test_run_start_rate_limit(app):
    client = app.test_client()
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}
    codes = []
    for _ in range(14):
        codes.append(client.post("/api/run", json={"task": "Summarise the market"}, headers=headers).status_code)
        app.extensions["noir_runner"].wait(5)
    assert 429 in codes


def test_generated_token_when_none_configured():
    settings = Settings(token="", provider="mock")
    application = create_app(settings, build_runner(settings))
    assert application.config["NOIR_TOKEN_GENERATED"] is True
    assert len(application.config["NOIR_ACCESS_TOKEN"]) >= 24
    application.extensions["noir_runner"].shutdown()

"""Flask UI and JSON API around the agent runner.

Security model (all enforced in code):

* binds to localhost by default (see ``noir_agent.cli``); non-loopback binds require an explicit token
* every page and endpoint except ``/login`` and ``/healthz`` requires authentication
  (session cookie after login, or ``Authorization: Bearer <token>`` for scripts)
* session-authenticated POSTs must carry a CSRF token; bearer-authenticated requests are not cookie based
* Host header allow-list (DNS-rebinding protection), request size limit, rate limits
* strict Content-Security-Policy; the UI renders agent output with ``textContent`` only
* error responses are generic; details go to the redacted log
"""

from __future__ import annotations

import logging
import secrets
from datetime import timedelta
from functools import wraps

from flask import Flask, Response, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException

from .. import __version__
from ..config import LOOPBACK_HOSTS, Settings, load_settings
from ..core.runner import AgentRunner, RunnerBusy
from ..factory import build_runner
from ..redaction import redact
from .security import RateLimiter, clean_task, new_csrf_token, safe_equal

logger = logging.getLogger("noir_agent.web")

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"
)
STATE_CHANGING = {"POST", "PUT", "PATCH", "DELETE"}


def create_app(settings: Settings | None = None, runner: AgentRunner | None = None) -> Flask:
    settings = settings or load_settings()
    app = Flask(__name__)

    generated_token = not settings.token
    token = settings.token or secrets.token_urlsafe(24)
    app.config.update(
        SECRET_KEY=settings.secret_key or secrets.token_hex(32),
        MAX_CONTENT_LENGTH=settings.max_request_bytes,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=settings.secure_cookies,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        NOIR_ACCESS_TOKEN=token,
        NOIR_TOKEN_GENERATED=generated_token,
        TESTING=False,
    )

    runner = runner or build_runner(settings)
    app.extensions["noir_runner"] = runner

    allowed_hosts = set(LOOPBACK_HOSTS) | {h.lower() for h in settings.allowed_hosts}
    if settings.host not in ("0.0.0.0", "::"):
        allowed_hosts.add(settings.host.lower())

    login_failures = RateLimiter(max_events=5, window_seconds=300)
    run_limiter = RateLimiter(max_events=10, window_seconds=60)
    api_limiter = RateLimiter(max_events=240, window_seconds=60)

    def client_key() -> str:
        return request.remote_addr or "unknown"

    # ---- helpers ------------------------------------------------------------------------------
    def csrf_token() -> str:
        if "csrf" not in session:
            session["csrf"] = new_csrf_token()
        return session["csrf"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    def auth_method() -> str | None:
        if session.get("auth") is True:
            return "session"
        header = request.headers.get("Authorization", "")
        if header.startswith("Bearer ") and safe_equal(header[7:].strip(), token):
            return "bearer"
        return None

    def csrf_ok() -> bool:
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
        expected = session.get("csrf", "")
        return bool(sent) and bool(expected) and safe_equal(sent, expected)

    def error(status: int, message: str):
        return jsonify({"error": message}), status

    def require_auth(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            method = auth_method()
            if method is None:
                if request.path.startswith("/api/"):
                    return error(401, "authentication required")
                return redirect(url_for("login"))
            if method == "session" and request.method in STATE_CHANGING and not csrf_ok():
                return error(403, "missing or invalid CSRF token")
            if request.path.startswith("/api/") and not api_limiter.check_and_hit(client_key()):
                return error(429, "too many requests")
            return view(*args, **kwargs)

        return wrapper

    # ---- hooks ---------------------------------------------------------------------------------
    @app.before_request
    def check_host():
        host = (request.host or "").lower()
        hostname = host.rsplit(":", 1)[0] if not host.startswith("[") else host.split("]")[0] + "]"
        if hostname.strip("[]") not in {h.strip("[]") for h in allowed_hosts}:
            return error(400, "invalid host")
        return None

    @app.after_request
    def security_headers(response: Response) -> Response:
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # ---- pages ---------------------------------------------------------------------------------
    @app.get("/")
    @require_auth
    def index():
        return render_template("index.html", version=__version__, max_task_chars=settings.max_task_chars)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            return render_template("login.html", version=__version__, error=None)
        if not csrf_ok():
            return render_template("login.html", version=__version__, error="Session expired. Please try again."), 403
        key = client_key()
        if login_failures.blocked(key):
            return render_template("login.html", version=__version__, error="Too many attempts. Try again later."), 429
        submitted = request.form.get("token", "")
        if submitted and safe_equal(submitted.strip(), token):
            session.clear()
            session["auth"] = True
            session["csrf"] = new_csrf_token()
            session.permanent = True
            return redirect(url_for("index"))
        login_failures.hit(key)
        return render_template("login.html", version=__version__, error="Invalid access token."), 401

    @app.post("/logout")
    @require_auth
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/healthz")
    def healthz():
        return jsonify({"status": "ok", "version": __version__})

    # ---- API -----------------------------------------------------------------------------------
    @app.get("/api/info")
    @require_auth
    def info():
        agent = runner.agent
        return jsonify(
            {
                "name": "NoirAgent",
                "version": __version__,
                "mode": "simulation",
                "provider": agent.provider.name,
                "model": agent.model,
                "tools": agent.registry.names(),
                "limits": vars(agent.limits),
            }
        )

    @app.post("/api/run")
    @require_auth
    def start_run():
        if not run_limiter.check_and_hit(client_key()):
            return error(429, "too many runs started; slow down")
        payload = request.get_json(silent=True)
        task = clean_task(payload.get("task") if isinstance(payload, dict) else None, settings.max_task_chars)
        if task is None:
            return error(400, f"task must be a non-empty string of at most {settings.max_task_chars} characters")
        try:
            run_id = runner.start(task)
        except RunnerBusy:
            return error(409, "a run is already in progress")
        return jsonify({"run_id": run_id}), 202

    @app.post("/api/cancel")
    @require_auth
    def cancel_run():
        return jsonify({"cancelled": runner.cancel("user")})

    @app.get("/api/state")
    @require_auth
    def state():
        try:
            since = max(0, int(request.args.get("since", "0")))
        except ValueError:
            return error(400, "invalid 'since'")
        return jsonify(runner.state.snapshot(since))

    # ---- errors --------------------------------------------------------------------------------
    @app.errorhandler(HTTPException)
    def http_error(exc: HTTPException):
        names = {400: "bad request", 401: "authentication required", 403: "forbidden", 404: "not found",
                 405: "method not allowed", 413: "request too large", 429: "too many requests"}
        code = exc.code or 500
        return error(code, names.get(code, "request failed"))

    @app.errorhandler(Exception)
    def unexpected(exc: Exception):
        logger.error("unhandled error: %s", redact(repr(exc)))
        return error(500, "internal error")

    return app

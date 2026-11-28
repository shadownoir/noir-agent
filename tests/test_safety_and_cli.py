"""Checks that the publishable version cannot trade for real and that startup defaults are safe."""

import re
import socket
from pathlib import Path

import pytest

from noir_agent import cli
from noir_agent.config import Settings, load_settings
from noir_agent.demo.market import SimulatedMarket
from noir_agent.demo.tools import build_demo_registry
from noir_agent.providers.mock import MockProvider
from helpers import run_agent

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "noir_agent"


def test_package_contains_no_exchange_integration():
    forbidden = re.compile("|".join(["cc" + "xt", "coin" + "ex", "binance", "bybit", "kucoin", r"api\.[a-z]+\.com/v\d"]), re.I)
    offenders = [str(p.relative_to(ROOT)) for p in PACKAGE.rglob("*.py") if forbidden.search(p.read_text(encoding="utf-8"))]
    assert offenders == []


def test_dependencies_do_not_include_trading_libraries():
    for name in ("requirements.txt", "pyproject.toml", "requirements-dev.txt"):
        text = (ROOT / name).read_text(encoding="utf-8").lower()
        assert "cc" + "xt" not in text and "pandas" not in text, name


def test_demo_runs_without_any_network_access(monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("the demo attempted a network connection")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    status, *_ = run_agent(MockProvider(), build_demo_registry(SimulatedMarket()), task="Scan the market and place a paper order")
    assert status == "completed"


def test_every_tool_result_in_a_demo_run_is_marked_simulated():
    market = SimulatedMarket()
    registry = build_demo_registry(market)
    for name, args in [("list_markets", {}), ("get_ticker", {"symbol": "ALFA"}), ("get_candles", {"symbol": "ALFA"}), ("get_portfolio", {})]:
        assert registry.get(name).handler(args)["simulated"] is True
    assert registry.get("place_paper_order").handler({"symbol": "CHRL", "side": "buy", "quantity": 1})["simulated"] is True


# ---- configuration defaults ----------------------------------------------------------------------
def test_secure_defaults():
    settings = Settings()
    assert settings.host == "127.0.0.1" and settings.is_loopback
    assert settings.debug is False
    assert settings.provider == "mock"
    assert settings.secure_cookies is False and settings.token == ""


def test_environment_overrides_and_bad_values(monkeypatch):
    monkeypatch.setenv("NOIR_PORT", "6001")
    monkeypatch.setenv("NOIR_MAX_ITERATIONS", "not-a-number")
    monkeypatch.setenv("NOIR_DEBUG", "true")
    monkeypatch.setenv("NOIR_ALLOWED_HOSTS", "a.example, b.example")
    settings = load_settings()
    assert settings.port == 6001 and settings.max_iterations == 8 and settings.debug is True
    assert settings.allowed_hosts == ("a.example", "b.example")


# ---- CLI guards ------------------------------------------------------------------------------------
def test_cli_refuses_remote_bind_without_explicit_opt_in(capsys, monkeypatch):
    monkeypatch.delenv("NOIR_TOKEN", raising=False)
    assert cli.main(["serve", "--host", "0.0.0.0"]) == 2
    assert "Refusing to bind" in capsys.readouterr().err


def test_cli_refuses_remote_bind_without_a_configured_token(capsys, monkeypatch):
    monkeypatch.delenv("NOIR_TOKEN", raising=False)
    monkeypatch.setattr(cli, "load_settings", lambda: Settings(token=""))
    assert cli.main(["serve", "--host", "0.0.0.0", "--allow-remote"]) == 2
    assert "explicit NOIR_TOKEN" in capsys.readouterr().err


def test_cli_refuses_debug_on_a_remote_address(capsys, monkeypatch):
    monkeypatch.setattr(cli, "load_settings", lambda: Settings(token="x" * 30))
    assert cli.main(["serve", "--host", "0.0.0.0", "--allow-remote", "--debug"]) == 2
    assert "Debug mode" in capsys.readouterr().err


def test_cli_demo_command_completes(capsys):
    assert cli.main(["demo", "Scan the simulated market and place one small paper order."]) == 0
    out = capsys.readouterr().out
    assert "place_paper_order" in out and "completed" in out and "simulation" in out.lower() or "simulated" in out.lower()


def test_flask_debug_is_never_enabled_by_the_code_paths():
    source = (PACKAGE / "cli.py").read_text(encoding="utf-8") + (PACKAGE / "web" / "app.py").read_text(encoding="utf-8")
    assert "debug=True" not in source
    assert "shell=True" not in "".join(p.read_text(encoding="utf-8") for p in PACKAGE.rglob("*.py"))
    assert pytest  # keep import used

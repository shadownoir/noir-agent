"""Command line entry points: ``noir-agent serve`` and ``noir-agent demo``."""

from __future__ import annotations

import argparse
import dataclasses
import os
import sys
import time

from .config import Settings, load_settings
from .redaction import install_logging


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="noir-agent", description="NoirAgent: experimental LLM agent orchestration demo.")
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="start the web UI (default)")
    serve.add_argument("--host", help="bind address (default 127.0.0.1)")
    serve.add_argument("--port", type=int, help="port (default 5050)")
    serve.add_argument("--provider", help="LLM provider: mock (default) or anthropic")
    serve.add_argument("--model", help="model name for the provider")
    serve.add_argument("--debug", action="store_true", help="Flask debug mode (loopback only, off by default)")
    serve.add_argument("--allow-remote", action="store_true", help="allow binding to a non-loopback address (requires NOIR_TOKEN)")

    demo = sub.add_parser("demo", help="run one task in the terminal with the mock provider")
    demo.add_argument("task", nargs="?", default="Scan the simulated market and place one small paper order.")
    return parser


def _apply_overrides(settings: Settings, args: argparse.Namespace) -> Settings:
    updates = {}
    for field in ("host", "port", "provider", "model"):
        value = getattr(args, field, None)
        if value:
            updates[field] = value.lower() if field == "provider" else value
    if getattr(args, "debug", False):
        updates["debug"] = True
    return dataclasses.replace(settings, **updates)


def _serve(args: argparse.Namespace) -> int:
    from .web.app import create_app

    settings = _apply_overrides(load_settings(), args)
    if not settings.is_loopback:
        if not args.allow_remote:
            print(f"Refusing to bind to {settings.host}: use --allow-remote and set NOIR_TOKEN to expose the server.", file=sys.stderr)
            return 2
        if not settings.token:
            print("Refusing to expose the server without an explicit NOIR_TOKEN.", file=sys.stderr)
            return 2
    if settings.debug and not settings.is_loopback:
        print("Debug mode is only allowed on a loopback address.", file=sys.stderr)
        return 2

    os.makedirs("logs", exist_ok=True)
    install_logging(log_file=os.path.join("logs", "noir_agent.log"))

    try:
        app = create_app(settings)
    except Exception as exc:  # noqa: BLE001 - configuration errors (e.g. missing optional provider) end here
        print(f"Could not start: {exc}", file=sys.stderr)
        return 1

    print(f"NoirAgent {settings.provider} provider - simulation only. Listening on http://{settings.host}:{settings.port}")
    if app.config["NOIR_TOKEN_GENERATED"]:
        print(f"Access token (generated for this run): {app.config['NOIR_ACCESS_TOKEN']}")
    else:
        print("Access token: taken from NOIR_TOKEN")
    try:
        app.run(host=settings.host, port=settings.port, debug=settings.debug, use_reloader=False, threaded=True)
    finally:
        app.extensions["noir_runner"].shutdown()
    return 0


def _demo(args: argparse.Namespace) -> int:
    from .factory import build_runner

    settings = dataclasses.replace(load_settings(), provider="mock")
    runner = build_runner(settings)
    runner.start(args.task)
    seen = 0
    try:
        while True:
            snap = runner.state.snapshot(seen)
            for ev in snap["events"]:
                seen = ev["seq"]
                detail = ev.get("text") or ev.get("name") or ev.get("message") or ev.get("task") or ev.get("status") or ""
                print(f"[{ev['time']}] {ev['kind']:<14} {detail}")
            if snap["status"] != "running":
                break
            time.sleep(0.1)
        usage = runner.state.snapshot()["usage"]
        print(f"\nStatus: {snap['status']}  tokens: {usage.get('total_tokens', 0)}  est. cost: ${usage.get('estimated_cost_usd', 0):.4f}")
        return 0 if snap["status"] == "completed" else 1
    finally:
        runner.shutdown()


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "demo":
        return _demo(args)
    if args.command is None:  # plain `noir-agent` behaves like `noir-agent serve`
        args = parser.parse_args(["serve"])
    return _serve(args)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

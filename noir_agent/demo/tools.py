"""Tool definitions for the simulated market. These double as examples of how to define tools."""

from __future__ import annotations

from ..core.tools import Tool, ToolError, ToolRegistry
from .market import MarketError, SimulatedMarket, TIMEFRAMES


def _guard(fn):
    def wrapper(args):
        try:
            return fn(args)
        except MarketError as exc:
            raise ToolError(str(exc)) from None

    return wrapper


def build_demo_registry(market: SimulatedMarket) -> ToolRegistry:
    """Register the demo tools. Every schema is strict: unknown arguments are rejected."""
    registry = ToolRegistry()
    symbols = market.symbols

    registry.register(
        Tool(
            name="list_markets",
            description="List simulated assets with last price and 24h change, largest moves first. Fictional data.",
            input_schema={
                "type": "object",
                "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 10, "default": 5}},
            },
            handler=_guard(lambda a: market.list_markets(a.get("limit", 5))),
        )
    )
    registry.register(
        Tool(
            name="get_ticker",
            description="Latest simulated price and 24h change for one asset.",
            input_schema={
                "type": "object",
                "properties": {"symbol": {"type": "string", "enum": symbols}},
                "required": ["symbol"],
            },
            handler=_guard(lambda a: market.ticker(a["symbol"])),
        )
    )
    registry.register(
        Tool(
            name="get_candles",
            description="Simulated OHLC candles for one asset (oldest first).",
            input_schema={
                "type": "object",
                "properties": {
                    "symbol": {"type": "string", "enum": symbols},
                    "timeframe": {"type": "string", "enum": list(TIMEFRAMES), "default": "1h"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 48, "default": 24},
                },
                "required": ["symbol"],
            },
            handler=_guard(lambda a: market.candles(a["symbol"], a.get("timeframe", "1h"), a.get("limit", 24))),
        )
    )
    registry.register(
        Tool(
            name="get_portfolio",
            description="Current simulated (paper) portfolio: cash, positions and equity.",
            input_schema={"type": "object", "properties": {}},
            handler=_guard(lambda a: market.portfolio()),
        )
    )
    registry.register(
        Tool(
            name="place_paper_order",
            description=(
                "Place a SIMULATED spot market order in the paper portfolio. No real order is ever sent. "
                "There is no leverage or shorting, and the simulator enforces size limits."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "symbol": {"type": "string", "enum": symbols},
                    "side": {"type": "string", "enum": ["buy", "sell"]},
                    "quantity": {"type": "number", "exclusiveMinimum": 0, "maximum": 100000},
                },
                "required": ["symbol", "side", "quantity"],
            },
            handler=_guard(lambda a: market.place_order(a["symbol"], a["side"], float(a["quantity"]))),
            permission="simulated_write",
        )
    )
    return registry

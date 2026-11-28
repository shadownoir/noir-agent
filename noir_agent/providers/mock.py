"""Deterministic mock provider for demos and tests.

It behaves like a small, well-mannered analyst model working on the simulated market: it asks for
data with parallel tool calls, looks at one asset, optionally places a *paper* order when the task
asks for one, and then writes a summary. It never touches the network and needs no API key.

For tests it can also simulate a slow or hanging model (``delay``, ``hang_first_calls``).
"""

from __future__ import annotations

import json
import re
import threading
import time
from typing import Any

from ..core.pruner import estimate_tokens
from ..core.types import LLMResponse, Message, Usage

_UNTRUSTED = re.compile(r"<untrusted_tool_output[^>]*>\n(.*)\n</untrusted_tool_output>", re.S)
_ORDER_WORDS = re.compile(r"\b(paper|order|buy|trade|simulate)\b", re.I)


def parse_tool_json(content: str) -> Any:
    """Parse the JSON payload inside an untrusted-output wrapper. Returns None when it is not valid JSON."""
    match = _UNTRUSTED.search(content)
    body = match.group(1) if match else content
    try:
        return json.loads(body)
    except ValueError:
        return None


def _tool_results(messages: list[Message]) -> dict[str, Any]:
    """Map tool name -> parsed JSON of its most recent successful result."""
    names: dict[str, str] = {}
    results: dict[str, Any] = {}
    for message in messages:
        content = message.get("content", [])
        if isinstance(content, str):
            continue
        for block in content:
            if block.get("type") == "tool_use":
                names[block["id"]] = block["name"]
            elif block.get("type") == "tool_result" and not block.get("is_error"):
                parsed = parse_tool_json(str(block.get("content", "")))
                if parsed is not None and block["tool_use_id"] in names:
                    results[names[block["tool_use_id"]]] = parsed
    return results


def _first_text(messages: list[Message]) -> str:
    content = messages[0].get("content", []) if messages else []
    if isinstance(content, str):
        return content
    return " ".join(b.get("text", "") for b in content if b.get("type") == "text")


class MockProvider:
    name = "mock"

    def __init__(self, *, delay: float = 0.0, hang_first_calls: int = 0) -> None:
        self.delay = delay
        self.hang_first_calls = hang_first_calls
        self.calls = 0
        self._lock = threading.Lock()

    # ------------------------------------------------------------------------------------------
    def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        tools: list[dict[str, Any]],
        max_tokens: int,
        model: str,
    ) -> LLMResponse:
        with self._lock:
            self.calls += 1
            call_number = self.calls
        if call_number <= self.hang_first_calls:
            time.sleep(3600)  # simulates a hung model call; the agent abandons it via timeout/cancel
        if self.delay:
            time.sleep(self.delay)

        text, tool_calls = self._decide(messages, call_number)
        blocks: list[dict[str, Any]] = [{"type": "text", "text": text}] if text else []
        blocks.extend(tool_calls)

        in_tokens = estimate_tokens(messages) + (len(system) + len(json.dumps(tools))) // 4
        out_tokens = max(1, len(text) // 4 + 25 * len(tool_calls))
        usage = Usage(
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            cache_read_tokens=0 if call_number == 1 else 300,
            cache_write_tokens=300 if call_number == 1 else 0,
        )
        return LLMResponse(blocks, "tool_use" if tool_calls else "end_turn", usage, model or "mock")

    # ------------------------------------------------------------------------------------------
    def _decide(self, messages: list[Message], n: int) -> tuple[str, list[dict[str, Any]]]:
        results = _tool_results(messages)
        task = _first_text(messages)

        def call(name: str, arguments: dict[str, Any], i: int) -> dict[str, Any]:
            return {"type": "tool_use", "id": f"mock_{n}_{i}", "name": name, "input": arguments}

        if "list_markets" not in results:
            return (
                "Scanning the simulated market and checking the paper portfolio.",
                [call("list_markets", {"limit": 5}, 1), call("get_portfolio", {}, 2)],
            )

        markets = results["list_markets"].get("markets", [])
        if not markets:
            return "The simulated market returned no assets, so there is nothing to analyse.", []
        top = max(markets, key=lambda m: abs(m.get("change_24h_pct", 0)))
        symbol = top["symbol"]

        if "get_candles" not in results:
            return (
                f"{symbol} has the largest simulated 24h move ({top['change_24h_pct']:+.2f}%). Pulling its latest price and 24 hourly candles.",
                [call("get_ticker", {"symbol": symbol}, 1), call("get_candles", {"symbol": symbol, "timeframe": "1h", "limit": 24}, 2)],
            )

        candles = results["get_candles"].get("candles", [])
        closes = [c["close"] for c in candles]
        short = sum(closes[-6:]) / max(1, len(closes[-6:])) if closes else 0.0
        long = sum(closes) / max(1, len(closes)) if closes else 0.0
        trend = "above" if short >= long else "below"
        price = results.get("get_ticker", {}).get("last", closes[-1] if closes else 0.0)

        if _ORDER_WORDS.search(task) and "place_paper_order" not in results and price:
            quantity = round(500.0 / float(price), 4)
            return (
                f"The 6-hour average is {trend} the 24-hour average. As requested I will place one small simulated (paper) order for {symbol}.",
                [call("place_paper_order", {"symbol": symbol, "side": "buy", "quantity": quantity}, 1)],
            )

        order = results.get("place_paper_order")
        lines = [
            f"Summary for the simulated market ({len(markets)} assets scanned).",
            f"- {symbol}: last {price} with a 6-hour average {trend} its 24-hour average.",
        ]
        if order:
            lines.append(f"- Paper order filled: {order.get('summary', 'simulated fill')}.")
        else:
            lines.append("- No order was placed.")
        lines.append("This is a simulation with fictional assets. It is not financial advice.")
        return "\n".join(lines), []

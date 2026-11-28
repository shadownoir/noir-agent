"""Deterministic simulated market with fictional assets and a paper portfolio.

Everything is generated locally from a seed. Prices are random walks, not data about any real market.
Safety rules are enforced here in code (spot only, no shorting, no leverage, per-order and position
caps), so they hold no matter what a model asks for.
"""

from __future__ import annotations

import random
import threading
from dataclasses import dataclass, field

ASSETS = {
    "ALFA": 120.0,
    "BRVO": 48.5,
    "CHRL": 9.8,
    "DLTA": 310.0,
    "ECHO": 2.45,
    "FOXT": 67.0,
}
TIMEFRAMES = {"1h": 1, "4h": 4}  # hours per candle

START_CASH = 10_000.0
MAX_ORDER_NOTIONAL = 1_000.0
MAX_OPEN_POSITIONS = 4
FEE_RATE = 0.001


class MarketError(Exception):
    """A request was rejected by the simulator's safety rules."""


def _walk(seed: int, base: float, steps: int, vol: float) -> list[float]:
    rng = random.Random(seed)
    price, series = base, []
    for _ in range(steps):
        price = max(0.01, price * (1 + rng.gauss(0, vol)))
        series.append(price)
    return series


@dataclass
class SimulatedMarket:
    seed: int = 7
    cash: float = START_CASH
    positions: dict[str, float] = field(default_factory=dict)
    orders: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        # 1-hour closes, 240 steps (10 days); the last close is the current price
        self._hourly = {
            symbol: _walk(self.seed * 1000 + i, base, 240, 0.006 + 0.002 * i)
            for i, (symbol, base) in enumerate(ASSETS.items())
        }

    # ---- read-only data ----------------------------------------------------------------------
    @property
    def symbols(self) -> list[str]:
        return list(ASSETS)

    def _require(self, symbol: str) -> str:
        if symbol not in self._hourly:
            raise MarketError(f"unknown symbol '{symbol[:16]}'. Known: {', '.join(ASSETS)}")
        return symbol

    def last_price(self, symbol: str) -> float:
        return round(self._hourly[self._require(symbol)][-1], 4)

    def change_24h_pct(self, symbol: str) -> float:
        closes = self._hourly[self._require(symbol)]
        return round((closes[-1] / closes[-25] - 1) * 100, 2)

    def list_markets(self, limit: int = 5) -> dict:
        rows = [
            {"symbol": s, "last": self.last_price(s), "change_24h_pct": self.change_24h_pct(s)}
            for s in ASSETS
        ]
        rows.sort(key=lambda r: abs(r["change_24h_pct"]), reverse=True)
        return {"simulated": True, "markets": rows[:limit]}

    def ticker(self, symbol: str) -> dict:
        symbol = self._require(symbol)
        return {"simulated": True, "symbol": symbol, "last": self.last_price(symbol), "change_24h_pct": self.change_24h_pct(symbol)}

    def candles(self, symbol: str, timeframe: str = "1h", limit: int = 24) -> dict:
        symbol = self._require(symbol)
        if timeframe not in TIMEFRAMES:
            raise MarketError(f"unsupported timeframe '{timeframe[:8]}'")
        closes = self._hourly[symbol]
        step = TIMEFRAMES[timeframe]  # resample the hourly series
        series = closes[::-1][::step][:limit][::-1]
        out = []
        for i, close in enumerate(series):
            rng = random.Random(self.seed * 7919 + sum(map(ord, symbol)) * 31 + i)  # stable across processes
            high = close * (1 + abs(rng.gauss(0, 0.003)))
            low = close * (1 - abs(rng.gauss(0, 0.003)))
            out.append({"open": round(series[i - 1] if i else close, 4), "high": round(high, 4), "low": round(low, 4), "close": round(close, 4)})
        return {"simulated": True, "symbol": symbol, "timeframe": timeframe, "candles": out}

    # ---- paper portfolio -----------------------------------------------------------------------
    def portfolio(self) -> dict:
        with self._lock:
            value = self.cash + sum(q * self.last_price(s) for s, q in self.positions.items())
            return {
                "simulated": True,
                "cash": round(self.cash, 2),
                "positions": {s: round(q, 6) for s, q in self.positions.items()},
                "equity": round(value, 2),
                "orders_placed": len(self.orders),
            }

    def place_order(self, symbol: str, side: str, quantity: float) -> dict:
        """Simulated spot market order. Rejected unless it satisfies every safety rule."""
        symbol = self._require(symbol)
        if side not in ("buy", "sell"):
            raise MarketError("side must be 'buy' or 'sell'")
        if not (quantity > 0):
            raise MarketError("quantity must be positive")
        price = self.last_price(symbol)
        notional = quantity * price
        if notional > MAX_ORDER_NOTIONAL:
            raise MarketError(f"order notional {notional:.2f} exceeds the simulator limit of {MAX_ORDER_NOTIONAL:.0f}")
        with self._lock:
            fee = notional * FEE_RATE
            if side == "buy":
                if notional + fee > self.cash:
                    raise MarketError("insufficient simulated cash")
                if symbol not in self.positions and len(self.positions) >= MAX_OPEN_POSITIONS:
                    raise MarketError(f"at most {MAX_OPEN_POSITIONS} simulated positions are allowed")
                self.cash -= notional + fee
                self.positions[symbol] = self.positions.get(symbol, 0.0) + quantity
            else:
                held = self.positions.get(symbol, 0.0)
                if quantity > held + 1e-12:
                    raise MarketError("cannot sell more than is held (no shorting in the simulator)")
                self.cash += notional - fee
                remaining = held - quantity
                if remaining <= 1e-12:
                    self.positions.pop(symbol, None)
                else:
                    self.positions[symbol] = remaining
            record = {"symbol": symbol, "side": side, "quantity": quantity, "price": price, "fee": round(fee, 4)}
            self.orders.append(record)
        return {
            "simulated": True,
            "filled": True,
            "summary": f"{side} {quantity} {symbol} @ {price} (simulated)",
            **record,
        }

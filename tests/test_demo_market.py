import pytest

from noir_agent.demo.market import MAX_ORDER_NOTIONAL, MarketError, SimulatedMarket
from noir_agent.demo.tools import build_demo_registry


def test_market_is_deterministic_for_a_seed_and_differs_between_seeds():
    a, b, c = SimulatedMarket(seed=7), SimulatedMarket(seed=7), SimulatedMarket(seed=8)
    assert a.list_markets() == b.list_markets()
    assert a.candles("ALFA") == b.candles("ALFA")
    assert a.list_markets() != c.list_markets()


def test_all_results_are_flagged_as_simulated():
    market = SimulatedMarket()
    assert market.list_markets()["simulated"] and market.ticker("ALFA")["simulated"]
    assert market.candles("BRVO", "4h", 10)["simulated"] and market.portfolio()["simulated"]


def test_buy_and_sell_update_the_paper_portfolio():
    market = SimulatedMarket()
    fill = market.place_order("CHRL", "buy", 50)
    assert fill["simulated"] and fill["filled"]
    portfolio = market.portfolio()
    assert portfolio["positions"] == {"CHRL": 50}
    assert portfolio["cash"] < 10_000
    market.place_order("CHRL", "sell", 50)
    assert market.portfolio()["positions"] == {}


@pytest.mark.parametrize(
    "symbol,side,quantity,message",
    [
        ("ALFA", "buy", 1000, "exceeds the simulator limit"),
        ("ALFA", "sell", 1, "cannot sell more than is held"),  # no shorting
        ("ALFA", "buy", -1, "positive"),
        ("ALFA", "hold", 1, "side"),
        ("NOPE", "buy", 1, "unknown symbol"),
    ],
)
def test_safety_rules_are_enforced_by_the_simulator(symbol, side, quantity, message):
    market = SimulatedMarket()
    with pytest.raises(MarketError, match=message):
        market.place_order(symbol, side, quantity)
    assert market.orders == []


def test_position_cap_and_cash_limit():
    market = SimulatedMarket()
    for symbol in ("CHRL", "ECHO", "BRVO", "FOXT"):
        market.place_order(symbol, "buy", 1)
    with pytest.raises(MarketError, match="at most"):
        market.place_order("ALFA", "buy", 1)
    poor = SimulatedMarket(cash=10)
    with pytest.raises(MarketError, match="insufficient"):
        poor.place_order("CHRL", "buy", 10)


def test_order_size_limit_value():
    assert MAX_ORDER_NOTIONAL == 1_000.0


def test_tool_schemas_have_no_leverage_or_exchange_concepts():
    registry = build_demo_registry(SimulatedMarket())
    order = next(d for d in registry.definitions() if d["name"] == "place_paper_order")
    assert set(order["input_schema"]["properties"]) == {"symbol", "side", "quantity"}
    assert order["input_schema"]["additionalProperties"] is False
    text = str(registry.definitions()).lower()
    assert "leverage" not in text.replace("no leverage", "")  # only mentioned to say it does not exist
    assert registry.get("place_paper_order").permission == "simulated_write"
    assert {registry.get(n).permission for n in ("list_markets", "get_ticker", "get_candles", "get_portfolio")} == {"read"}

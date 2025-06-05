"""
Tool definitions for function calling with Anthropic's Claude.
"""

# Import agent config to check current agent type
from agents import AGENT_CONFIG

# Define the tools for function calling
def get_tools():
    """Return the list of tools based on the current agent type."""
    # Base tools available for all agent types
    base_tools = [
    # {
    #     "name": "task_completed",
    #     "description": "final action when we want to stop the agent.",
    #     "input_schema": {
    #         "type": "object",
    #         "properties": {},
    #         "required": []
    #     }
    # },
    # Trading tools
    {
        "name": "buy_limit",
        "description": "Place a limit buy order on CoinEx spot market.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT')"
                },
                "amount": {
                    "type": "number",
                    "description": "Amount of the base currency to buy"
                },
                "price": {
                    "type": "number",
                    "description": "Limit price for the order"
                }
            },
            "required": ["symbol", "amount", "price"]
        }
    },
    {
        "name": "buy_market",
        "description": "Place a market buy order on CoinEx spot market using cost amount.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT')"
                },
                "cost": {
                    "type": "number",
                    "description": "Amount of quote currency to spend (e.g., amount of USDT)"
                }
            },
            "required": ["symbol", "cost"]
        }
    },
    {
        "name": "sell_limit",
        "description": "Place a limit sell order on CoinEx spot market.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT')"
                },
                "amount": {
                    "type": "number",
                    "description": "Amount of the base currency to sell"
                },
                "price": {
                    "type": "number",
                    "description": "Limit price for the order"
                }
            },
            "required": ["symbol", "amount", "price"]
        }
    },
    {
        "name": "sell_market",
        "description": "Place a market sell order on CoinEx spot market.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT')"
                },
                "amount": {
                    "type": "number",
                    "description": "Amount of the base currency to sell"
                }
            },
            "required": ["symbol", "amount"]
        }
    },
    # Market data tools
    {
        "name": "get_ticker",
        "description": "Get current ticker information for a symbol including price, bid, ask, and 24h volume.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT')"
                }
            },
            "required": ["symbol"]
        }
    },
    {
        "name": "get_order_book",
        "description": "Get the order book (market depth) for a symbol.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT')"
                },
                "limit": {
                    "type": "integer",
                    "description": "Number of orders to retrieve on each side. Default is 20."
                }
            },
            "required": ["symbol"]
        }
    },
    {
        "name": "get_ohlcv",
        "description": "Get OHLCV (candlestick) data for a symbol.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT')"
                },
                "timeframe": {
                    "type": "string",
                    "description": "Timeframe for candlesticks. Options: '1m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '12h', '1d', '3d', '1w', '1M'. Default is '1h'."
                },
                "limit": {
                    "type": "integer",
                    "description": "Number of candles to retrieve. Default is 100."
                }
            },
            "required": ["symbol"]
        }
    },
    # {
    #     "name": "get_available_markets",
    #     "description": "Get all available trading pairs on CoinEx.",
    #     "input_schema": {
    #         "type": "object",
    #         "properties": {},
    #         "required": []
    #     }
    # },
    {
        "name": "get_account_balance",
        "description": "Get account balance for all currencies.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    }
]

    return base_tools

# Get the tools based on the current agent configuration
tools = get_tools()

# Map tool names to their functions
def get_available_functions():
    """Return a dictionary mapping tool names to their function implementations."""
    from agents.tools.coinex.task_management import task_completed
    from agents.tools.coinex.buy_sell import buy_limit, buy_market, sell_limit, sell_market
    from agents.tools.coinex.market_data import get_ticker, get_order_book, get_ohlcv, get_available_markets, get_account_balance
    
    # Base tools available for all agent types
    available_functions = {
        # "task_completed": task_completed,
        # Trading functions
        "buy_limit": buy_limit,
        "buy_market": buy_market,
        "sell_limit": sell_limit,
        "sell_market": sell_market,
        # Market data functions
        "get_ticker": get_ticker,
        "get_order_book": get_order_book,
        "get_ohlcv": get_ohlcv,
        # "get_available_markets": get_available_markets,
        "get_account_balance": get_account_balance
    }
    
    return available_functions

"""
Tool definitions for function calling with Anthropic's Claude for CoinEx futures trading.
"""

# Import agent config to check current agent type
from agents import AGENT_CONFIG

# Define the tools for function calling
def get_tools():
    """Return the list of tools based on the current agent type."""
    # Base tools available for all agent types
    futures_tools = [
        # Trading tools
        {
        "name": "futures_buy_long",
        "description": "Open a long position (buy) on CoinEx futures market.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
                },
                "amount": {
                    "type": "number",
                    "description": "Contract amount to buy"
                },
                "price": {
                    "type": "number",
                    "description": "Limit price for the order. If not provided, a market order will be placed."
                },
                "leverage": {
                    "type": "number",
                    "description": "Leverage to use for the position (e.g., 5 for 5x leverage)"
                },
                "stop_loss": {
                    "type": "number",
                    "description": "Optional stop loss price"
                },
                "take_profit": {
                    "type": "number",
                    "description": "Optional take profit price"
                }
            },
            "required": ["symbol", "amount", "leverage"]
        }
    },
    {
        "name": "futures_sell_short",
        "description": "Open a short position (sell) on CoinEx futures market.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
                },
                "amount": {
                    "type": "number",
                    "description": "Contract amount to sell"
                },
                "price": {
                    "type": "number",
                    "description": "Limit price for the order. If not provided, a market order will be placed."
                },
                "leverage": {
                    "type": "number",
                    "description": "Leverage to use for the position (e.g., 5 for 5x leverage)"
                },
                "stop_loss": {
                    "type": "number",
                    "description": "Optional stop loss price"
                },
                "take_profit": {
                    "type": "number",
                    "description": "Optional take profit price"
                }
            },
            "required": ["symbol", "amount", "leverage"]
        }
    },
    {
        "name": "futures_close_position",
        "description": "Close an open position on CoinEx futures market.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
                },
                "position_id": {
                    "type": "string",
                    "description": "ID of the position to close. If not provided, all positions for the symbol will be closed."
                },
                "amount": {
                    "type": "number",
                    "description": "Amount to close. If not provided, the entire position will be closed."
                },
                "price": {
                    "type": "number",
                    "description": "Limit price for the closing order. If not provided, a market order will be placed."
                }
            },
            "required": ["symbol"]
        }
    },
    # Position management tools
    {
        "name": "futures_set_leverage",
        "description": "Set leverage for a symbol on CoinEx futures market.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
                },
                "leverage": {
                    "type": "number",
                    "description": "Leverage value to set (e.g., 5 for 5x leverage)"
                }
            },
            "required": ["symbol", "leverage"]
        }
    },
    {
        "name": "futures_set_stop_loss",
        "description": "Set or modify stop loss for an open position.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
                },
                "position_id": {
                    "type": "string",
                    "description": "ID of the position to set stop loss for"
                },
                "price": {
                    "type": "number",
                    "description": "Stop loss price"
                }
            },
            "required": ["symbol", "price"]
        }
    },
    {
        "name": "futures_set_take_profit",
        "description": "Set or modify take profit for an open position.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
                },
                "position_id": {
                    "type": "string",
                    "description": "ID of the position to set take profit for"
                },
                "price": {
                    "type": "number",
                    "description": "Take profit price"
                }
            },
            "required": ["symbol", "price"]
        }
    },
    # Order management tools
    {
        "name": "futures_cancel_order",
        "description": "Cancel an open order on CoinEx futures market.",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The ID of the order to cancel"
                },
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
                }
            },
            "required": ["order_id", "symbol"]
        }
    },
    {
        "name": "futures_cancel_all_orders",
        "description": "Cancel all open orders on CoinEx futures market, optionally filtered by symbol.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT'). If not provided, cancels orders for all symbols."
                }
            },
            "required": []
        }
    },
    {
        "name": "futures_get_open_orders",
        "description": "Get all open orders on CoinEx futures market, optionally filtered by symbol.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT'). If not provided, returns orders for all symbols."
                }
            },
            "required": []
        }
    },
    {
        "name": "futures_get_order_status",
        "description": "Get the status of a specific order on CoinEx futures market.",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The ID of the order to check"
                },
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
                }
            },
            "required": ["order_id", "symbol"]
        }
    },
    # Position information tools
    {
        "name": "futures_get_positions",
        "description": "Get all open positions on CoinEx futures market, optionally filtered by symbol.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT'). If not provided, returns positions for all symbols."
                }
            },
            "required": []
        }
    },
    {
        "name": "futures_get_position_details",
        "description": "Get detailed information about a specific position.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
                },
                "position_id": {
                    "type": "string",
                    "description": "ID of the position to get details for"
                }
            },
            "required": ["symbol"]
        }
    },
    # Market data tools
    {
        "name": "futures_get_ticker",
        "description": "Get current ticker information for a futures symbol including price, bid, ask, and 24h volume.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
                }
            },
            "required": ["symbol"]
        }
    },
    {
        "name": "futures_get_order_book",
        "description": "Get the order book (market depth) for a futures symbol.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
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
        "name": "futures_get_ohlcv",
        "description": "Get OHLCV (candlestick) data for a futures symbol.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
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
    {
        "name": "futures_get_funding_rate",
        "description": "Get current and predicted funding rate for a futures symbol.",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Trading pair symbol (e.g., 'BTC/USDT:USDT')"
                }
            },
            "required": ["symbol"]
        }
    },
    {
        "name": "futures_get_account_balance",
        "description": "Get futures account balance for all currencies.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "futures_get_available_markets",
        "description": "Get top 10 most volatile futures trading pairs on CoinEx sorted by 24h price change percentage. Returns the markets with the biggest price movements for best trading opportunities.",
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "Number of top markets to return (default: 10)"
                }
            },
            "required": []
        }
    },
    {
        "name": "futures_rest_time",
        "description": "Allow the trading agent to take a break for a specified duration. During this time, the agent will not actively monitor the market but existing positions and orders remain active.",
        "input_schema": {
            "type": "object",
            "properties": {
                "duration_minutes": {
                    "type": "integer",
                    "description": "Duration in minutes for the rest period"
                },
                "reason": {
                    "type": "string",
                    "description": "Optional reason for taking a break, for logging purposes"
                }
            },
            "required": ["duration_minutes"]
        }
    }
]

    return futures_tools

# Get the tools based on the current agent configuration
tools = get_tools()

# Map tool names to their functions
def get_available_functions():
    """Return a dictionary mapping tool names to their function implementations."""
    from agents.tools.coinexFeature.trade import futures_buy_long, futures_sell_short, futures_close_position
    from agents.tools.coinexFeature.position import (
        futures_set_leverage, futures_set_stop_loss, futures_set_take_profit,
        futures_get_positions, futures_get_position_details
    )
    from agents.tools.coinexFeature.market_data import (
        futures_get_ticker, futures_get_order_book, futures_get_ohlcv,
        futures_get_funding_rate, futures_get_account_balance, futures_get_available_markets
    )
    from agents.tools.coinexFeature.order_management import (
        futures_cancel_order, futures_cancel_all_orders,
        futures_get_open_orders, futures_get_order_status
    )
    from agents.tools.coinexFeature.task_management import futures_rest_time
    
    # Base tools available for all agent types
    available_functions = {
        # Trading functions
        "futures_buy_long": futures_buy_long,
        "futures_sell_short": futures_sell_short,
        "futures_close_position": futures_close_position,
        
        # Position management functions
        "futures_set_leverage": futures_set_leverage,
        "futures_set_stop_loss": futures_set_stop_loss,
        "futures_set_take_profit": futures_set_take_profit,
        "futures_get_positions": futures_get_positions,
        "futures_get_position_details": futures_get_position_details,
        
        # Order management functions
        "futures_cancel_order": futures_cancel_order,
        "futures_cancel_all_orders": futures_cancel_all_orders,
        "futures_get_open_orders": futures_get_open_orders,
        "futures_get_order_status": futures_get_order_status,
        
        # Market data functions
        "futures_get_ticker": futures_get_ticker,
        "futures_get_order_book": futures_get_order_book,
        "futures_get_ohlcv": futures_get_ohlcv,
        "futures_get_funding_rate": futures_get_funding_rate,
        "futures_get_available_markets": futures_get_available_markets,
        "futures_get_account_balance": futures_get_account_balance,
        
        # Task management
        "futures_rest_time": futures_rest_time
    }
    
    return available_functions

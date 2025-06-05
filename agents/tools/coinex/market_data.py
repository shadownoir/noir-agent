from agents.tools.coinex.coinex_utils import get_coinex_client
import logging
import time
import pandas as pd
from datetime import datetime

def get_ticker(symbol):
    """
    Get current ticker information for a symbol.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT')
    
    Returns:
        dict: Ticker information including current price, bid, ask, 24h volume, etc.
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Get ticker information
        ticker = client.fetch_ticker(symbol)
        
        # Create response with safe key access
        response = {
            "success": True,
            "ticker": ticker,
            "message": f"Successfully fetched ticker for {symbol}"
        }
        
        # Safely add ticker fields with defaults for missing keys
        ticker_fields = {
            "last_price": "last",
            "bid": "bid",
            "ask": "ask",
            "24h_high": "high",
            "24h_low": "low",
            "24h_volume": "volume",
            "timestamp": "timestamp",
            "datetime": "datetime"
        }
        
        for response_key, ticker_key in ticker_fields.items():
            try:
                response[response_key] = ticker[ticker_key]
            except (KeyError, TypeError):
                response[response_key] = None
                logging.warning(f"Key '{ticker_key}' not found in ticker response for {symbol}")
        
        logging.info(f"Successfully fetched ticker for {symbol}")
        return response
    except Exception as e:
        logging.error(f"Error fetching ticker: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to fetch ticker: {str(e)}"
        }

def get_order_book(symbol, limit=20):
    """
    Get the order book (market depth) for a symbol.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT')
        limit (int, optional): Number of orders to retrieve on each side. Default is 20.
    
    Returns:
        dict: Order book with bids and asks
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Get order book
        order_book = client.fetch_order_book(symbol, limit)
        
        # Create response with safe key access
        response = {
            "success": True,
            "order_book": order_book,
            "message": f"Successfully fetched order book for {symbol}"
        }
        
        # Safely extract bids and asks
        try:
            response["bids"] = order_book.get('bids', [])
            response["asks"] = order_book.get('asks', [])
            
            # Extract top bid and ask
            response["top_bid"] = response["bids"][0] if response["bids"] else None
            response["top_ask"] = response["asks"][0] if response["asks"] else None
        except (KeyError, TypeError, IndexError) as e:
            logging.warning(f"Error extracting bids/asks from order book: {str(e)}")
            response["bids"] = []
            response["asks"] = []
            response["top_bid"] = None
            response["top_ask"] = None
        
        # Safely extract timestamp and format datetime
        try:
            response["timestamp"] = order_book.get('timestamp')
            if response["timestamp"]:
                response["datetime"] = datetime.fromtimestamp(response["timestamp"]/1000).strftime('%Y-%m-%d %H:%M:%S')
            else:
                response["datetime"] = None
        except (KeyError, TypeError, ValueError) as e:
            logging.warning(f"Error extracting timestamp from order book: {str(e)}")
            response["timestamp"] = None
            response["datetime"] = None
        
        logging.info(f"Successfully fetched order book for {symbol}")
        return response
    except Exception as e:
        logging.error(f"Error fetching order book: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to fetch order book: {str(e)}"
        }

def get_ohlcv(symbol, timeframe='1h', limit=100):
    """
    Get OHLCV (candlestick) data for a symbol.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT')
        timeframe (str, optional): Timeframe for candlesticks. 
                                  Options: '1m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '12h', '1d', '3d', '1w', '1M'
                                  Default is '1h'.
        limit (int, optional): Number of candles to retrieve. Default is 100.
    
    Returns:
        dict: OHLCV data in candlestick format
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Create response with default values
        response = {
            "success": True,
            "timeframe": timeframe,
            "current_price": None,
            "price_change": None,
            "price_change_pct": None,
            "message": f"Successfully fetched OHLCV data for {symbol} with timeframe {timeframe}"
        }
        
        try:
            # Get OHLCV data
            ohlcv = client.fetch_ohlcv(symbol, timeframe, limit=limit)
            response["ohlcv"] = ohlcv
            
            # Handle empty response
            if not ohlcv or len(ohlcv) == 0:
                logging.warning(f"Empty OHLCV data returned for {symbol} with timeframe {timeframe}")
                return response
            
            # Convert to DataFrame for easier analysis
            try:
                df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
                df['datetime'] = pd.to_datetime(df['timestamp'], unit='ms')
                
                # Calculate some basic indicators if we have data
                if len(df) > 0:
                    try:
                        response["current_price"] = float(df['close'].iloc[-1])
                        response["price_change"] = float(df['close'].iloc[-1] - df['open'].iloc[0])
                        if df['open'].iloc[0] != 0:  # Avoid division by zero
                            response["price_change_pct"] = float((response["price_change"] / df['open'].iloc[0]) * 100)
                    except (IndexError, ValueError, TypeError) as e:
                        logging.warning(f"Error calculating price indicators: {str(e)}")
            except Exception as e:
                logging.warning(f"Error processing OHLCV data into DataFrame: {str(e)}")
        except Exception as e:
            logging.warning(f"Error fetching OHLCV data from exchange: {str(e)}")
            response["ohlcv"] = []
        
        logging.info(f"Successfully fetched OHLCV data for {symbol} with timeframe {timeframe}")
        return response
    except Exception as e:
        logging.error(f"Error fetching OHLCV data: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to fetch OHLCV data: {str(e)}"
        }

def get_available_markets():
    """
    Get all available trading pairs on CoinEx.
    
    Returns:
        dict: Available markets and their properties
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Create response with default values
        response = {
            "success": True,
            "markets": {},
            "symbols": [],
            "markets_by_quote": {},
            "count": 0,
            "message": "Fetching available markets"
        }
        
        try:
            # Load markets
            client.load_markets()
            
            # Get available symbols
            if hasattr(client, 'symbols') and client.symbols:
                response["symbols"] = client.symbols
                response["count"] = len(client.symbols)
            else:
                response["symbols"] = []
                response["count"] = 0
                logging.warning("No symbols found in client response")
            
            # Get markets dictionary
            if hasattr(client, 'markets') and client.markets:
                response["markets"] = client.markets
            else:
                logging.warning("No markets found in client response")
            
            # Get market details for common quote currencies
            common_quotes = ['USDT', 'BTC', 'ETH']
            markets_by_quote = {}
            
            for quote in common_quotes:
                try:
                    markets_by_quote[quote] = [s for s in response["symbols"] if s.endswith('/' + quote)]
                except Exception as e:
                    logging.warning(f"Error filtering markets for quote currency {quote}: {str(e)}")
                    markets_by_quote[quote] = []
            
            response["markets_by_quote"] = markets_by_quote
            response["message"] = f"Successfully fetched {response['count']} available markets"
            
        except Exception as e:
            logging.warning(f"Error loading markets: {str(e)}")
        
        logging.info(f"Successfully fetched {response['count']} available markets")
        return response
    except Exception as e:
        logging.error(f"Error fetching available markets: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to fetch available markets: {str(e)}"
        }

def get_account_balance():
    """
    Get account balance for all currencies.
    
    Returns:
        dict: Account balances
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Create response with default values
        response = {
            "success": True,
            "balance": {},
            "total": {},
            "free": {},
            "used": {},
            "non_zero_balances": {},
            "message": "Fetching account balance"
        }
        
        try:
            # Fetch balance
            balance = client.fetch_balance()
            response["balance"] = balance
            
            # Safely extract total, free, and used balances
            for balance_type in ['total', 'free', 'used']:
                try:
                    if balance_type in balance and balance[balance_type]:
                        response[balance_type] = balance[balance_type]
                except (KeyError, TypeError) as e:
                    logging.warning(f"Error extracting {balance_type} balance: {str(e)}")
                    response[balance_type] = {}
            
            # Filter out zero balances for cleaner output
            try:
                if 'total' in response and response['total']:
                    response["non_zero_balances"] = {currency: data for currency, data in response['total'].items() if data > 0}
            except Exception as e:
                logging.warning(f"Error filtering non-zero balances: {str(e)}")
                response["non_zero_balances"] = {}
            
            response["message"] = "Successfully fetched account balance"
            
        except Exception as e:
            logging.warning(f"Error fetching balance from exchange: {str(e)}")
        
        logging.info("Successfully fetched account balance")
        return response
    except Exception as e:
        logging.error(f"Error fetching account balance: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to fetch account balance: {str(e)}"
        }

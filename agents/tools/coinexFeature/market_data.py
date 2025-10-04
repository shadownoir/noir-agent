from agents.tools.coinexFeature.coinex_utils import get_coinex_futures_client
import logging

def futures_get_ticker(symbol):
    """
    Get current ticker information for a futures symbol including price, bid, ask, and 24h volume.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
    
    Returns:
        dict: Ticker information
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Get ticker
        ticker = client.fetch_ticker(symbol)
        
        message = f"Successfully retrieved ticker for {symbol}"
        logging.info(message)
        return {
            "success": True,
            "ticker": ticker,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error retrieving ticker: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to retrieve ticker: {str(e)}"
        }

def futures_get_order_book(symbol, limit=20):
    """
    Get the order book (market depth) for a futures symbol.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
        limit (int, optional): Number of orders to retrieve on each side. Default is 20.
    
    Returns:
        dict: Order book information
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Get order book
        order_book = client.fetch_order_book(symbol, limit)
        
        message = f"Successfully retrieved order book for {symbol} with limit {limit}"
        logging.info(message)
        return {
            "success": True,
            "order_book": order_book,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error retrieving order book: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to retrieve order book: {str(e)}"
        }

def futures_get_ohlcv(symbol, timeframe='1h', limit=100):
    """
    Get OHLCV (candlestick) data for a futures symbol.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
        timeframe (str, optional): Timeframe for candlesticks. Options: '1m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '12h', '1d', '3d', '1w', '1M'. Default is '1h'.
        limit (int, optional): Number of candles to retrieve. Default is 100.
    
    Returns:
        dict: OHLCV data
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Get OHLCV data
        ohlcv = client.fetch_ohlcv(symbol, timeframe, limit=limit)
        
        # Format the OHLCV data for better readability
        formatted_ohlcv = []
        for candle in ohlcv:
            timestamp, open_price, high, low, close, volume = candle
            formatted_candle = {
                "timestamp": timestamp,
                "datetime": client.iso8601(timestamp),
                "open": open_price,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume
            }
            formatted_ohlcv.append(formatted_candle)
        
        message = f"Successfully retrieved {len(formatted_ohlcv)} {timeframe} candles for {symbol}"
        logging.info(message)
        return {
            "success": True,
            "ohlcv": formatted_ohlcv,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error retrieving OHLCV data: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to retrieve OHLCV data: {str(e)}"
        }

def futures_get_funding_rate(symbol):
    """
    Get current and predicted funding rate for a futures symbol.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
    
    Returns:
        dict: Funding rate information
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Get funding rate
        funding_rate = client.fetch_funding_rate(symbol)
        
        message = f"Successfully retrieved funding rate for {symbol}"
        logging.info(message)
        return {
            "success": True,
            "funding_rate": funding_rate,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error retrieving funding rate: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to retrieve funding rate: {str(e)}"
        }

def futures_get_account_balance():
    """
    Get futures account balance for all currencies.
    
    Returns:
        dict: Account balance information
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Get account balance - try with explicit params for swap market
        balance = client.fetch_balance(params={'type': 'swap'})
        
        # Filter out zero balances for better readability
        non_zero_balances = {
            currency: data for currency, data in balance.get('total', {}).items()
            if data and float(data) > 0
        }
        
        message = "Successfully retrieved account balance"
        logging.info(message)
        return {
            "success": True,
            "balance": balance,
            "non_zero_balances": non_zero_balances,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error retrieving account balance: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to retrieve account balance: {str(e)}"
        }

def futures_get_available_markets(limit=10):
    """
    Get top 10 most volatile futures trading pairs on CoinEx based on 24h price change.
    
    Args:
        limit: Number of top markets to return (default: 10)
    
    Returns:
        dict: Top 10 most volatile futures markets
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Load markets
        client.load_markets()
        
        # Fetch tickers to get price change data
        tickers = client.fetch_tickers()
        
        # Create list of futures markets with their 24h price change
        markets_with_change = []
        
        for symbol, ticker in tickers.items():
            # Only include perpetual futures (symbols ending with :USDT)
            if ':USDT' in symbol:
                price_change_pct = ticker.get('percentage')
                
                # Skip if no price change data
                if price_change_pct is None:
                    continue
                    
                # Get other data
                last_price = ticker.get('last', 0)
                base_volume = ticker.get('baseVolume', 0) or 0
                quote_volume = ticker.get('quoteVolume', 0) or 0
                
                markets_with_change.append({
                    'symbol': symbol,
                    'price_change_pct': price_change_pct,
                    'abs_price_change': abs(price_change_pct),
                    'last_price': last_price,
                    'volume': base_volume or quote_volume
                })
        
        # Sort by absolute price change (descending) - most volatile first
        markets_with_change.sort(key=lambda x: x['abs_price_change'], reverse=True)
        
        # Get top markets (default 10)
        top_limit = limit if limit and isinstance(limit, int) and limit > 0 else 10
        top_markets = markets_with_change[:top_limit]
        
        # Extract data
        top_symbols = [m['symbol'] for m in top_markets]
        
        message = f"Top {len(top_symbols)} most volatile futures markets"
        logging.info(message)
        
        return {
            "success": True,
            "symbols": top_symbols,
            "price_changes": {m['symbol']: f"{m['price_change_pct']:.2f}%" for m in top_markets},
            "prices": {m['symbol']: m['last_price'] for m in top_markets},
            "message": message
        }
    except Exception as e:
        logging.error(f"Error retrieving available markets: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to retrieve available markets: {str(e)}"
        }

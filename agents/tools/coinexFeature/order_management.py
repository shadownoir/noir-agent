from agents.tools.coinexFeature.coinex_utils import get_coinex_futures_client
import logging

def futures_cancel_order(order_id, symbol):
    """
    Cancel an open order on CoinEx futures market.
    
    Args:
        order_id (str): The ID of the order to cancel
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
    
    Returns:
        dict: Result of the cancellation operation
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Cancel order
        result = client.cancel_order(order_id, symbol)
        
        message = f"Successfully cancelled order {order_id} for {symbol}"
        logging.info(message)
        return {
            "success": True,
            "result": result,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error cancelling order {order_id}: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to cancel order {order_id}: {str(e)}"
        }

def futures_cancel_all_orders(symbol=None):
    """
    Cancel all open orders on CoinEx futures market, optionally filtered by symbol.
    
    Args:
        symbol (str, optional): Trading pair symbol (e.g., 'BTC/USDT:USDT'). If not provided, cancels orders for all symbols.
    
    Returns:
        dict: Result of the cancellation operation
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Cancel orders
        if symbol:
            result = client.cancel_all_orders(symbol)
            message = f"Successfully cancelled all orders for {symbol}"
        else:
            # Get all open orders first
            open_orders = client.fetch_open_orders()
            symbols = set(order['symbol'] for order in open_orders)
            
            # Cancel orders for each symbol
            results = {}
            for sym in symbols:
                results[sym] = client.cancel_all_orders(sym)
            
            result = results
            message = "Successfully cancelled all orders across all symbols"
        
        logging.info(message)
        return {
            "success": True,
            "result": result,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error cancelling orders: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to cancel orders: {str(e)}"
        }

def futures_get_open_orders(symbol=None):
    """
    Get all open orders on CoinEx futures market, optionally filtered by symbol.
    
    Args:
        symbol (str, optional): Trading pair symbol (e.g., 'BTC/USDT:USDT'). If not provided, returns orders for all symbols.
    
    Returns:
        dict: Information about open orders
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Get open orders
        if symbol:
            orders = client.fetch_open_orders(symbol)
            message = f"Successfully retrieved open orders for {symbol}"
        else:
            orders = client.fetch_open_orders()
            message = "Successfully retrieved all open orders"
        
        logging.info(message)
        return {
            "success": True,
            "orders": orders,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error retrieving open orders: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to retrieve open orders: {str(e)}"
        }

def futures_get_order_status(order_id, symbol):
    """
    Get the status of a specific order on CoinEx futures market.
    
    Args:
        order_id (str): The ID of the order to check
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
    
    Returns:
        dict: Order information including status
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Get order status
        order = client.fetch_order(order_id, symbol)
        
        message = f"Successfully retrieved status for order {order_id} on {symbol}"
        logging.info(message)
        return {
            "success": True,
            "order": order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error retrieving order status: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to retrieve order status: {str(e)}"
        }

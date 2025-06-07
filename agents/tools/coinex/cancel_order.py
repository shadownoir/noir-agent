from agents.tools.coinex.coinex_utils import get_coinex_client
import logging

def cancel_order(order_id, symbol):
    """
    Cancel an open order on CoinEx spot market.
    
    Args:
        order_id (str): The ID of the order to cancel
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT')
    
    Returns:
        dict: Information about the canceled order including success status
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Cancel the order
        result = client.cancel_order(order_id, symbol)
        
        message = f"Successfully canceled order {order_id} for {symbol}"
        logging.info(message)
        return {
            "success": True,
            "result": result,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error canceling order: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to cancel order: {str(e)}"
        }

def cancel_all_orders(symbol=None):
    """
    Cancel all open orders, optionally filtered by symbol.
    
    Args:
        symbol (str, optional): Trading pair symbol (e.g., 'BTC/USDT'). 
                               If provided, only cancels orders for this symbol.
                               If None, cancels all open orders across all symbols.
    
    Returns:
        dict: Information about the canceled orders including success status and count
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Cancel all orders for the specified symbol or all symbols
        if symbol:
            result = client.cancel_all_orders(symbol)
            message = f"Successfully canceled all orders for {symbol}"
        else:
            # For canceling across all symbols, we need to get open orders first
            # and then cancel them one by one
            open_orders = client.fetch_open_orders()
            symbols = set([order['symbol'] for order in open_orders])
            
            results = {}
            for sym in symbols:
                results[sym] = client.cancel_all_orders(sym)
            
            result = results
            message = f"Successfully canceled all orders across {len(symbols)} symbols"
        
        logging.info(message)
        return {
            "success": True,
            "result": result,
            "message": message,
            "count": len(result) if isinstance(result, list) else 1
        }
    except Exception as e:
        logging.error(f"Error canceling all orders: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to cancel all orders: {str(e)}"
        }

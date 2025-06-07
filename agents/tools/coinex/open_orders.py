from agents.tools.coinex.coinex_utils import get_coinex_client
import logging

def get_open_orders(symbol=None):
    """
    Get a list of all open orders, optionally filtered by symbol.
    
    Args:
        symbol (str, optional): Trading pair symbol (e.g., 'BTC/USDT').
                               If provided, only returns orders for this symbol.
                               If None, returns all open orders across all symbols.
    
    Returns:
        dict: Information about open orders including success status and the orders list
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Fetch open orders
        if symbol:
            orders = client.fetch_open_orders(symbol)
            message = f"Successfully retrieved open orders for {symbol}"
        else:
            orders = client.fetch_open_orders()
            message = f"Successfully retrieved all open orders"
        
        # Format the orders for better readability
        formatted_orders = []
        for order in orders:
            formatted_order = {
                'id': order['id'],
                'symbol': order['symbol'],
                'type': order['type'],
                'side': order['side'],
                'price': order['price'],
                'amount': order['amount'],
                'filled': order['filled'],
                'remaining': order['remaining'],
                'cost': order['cost'],
                'status': order['status'],
                'timestamp': order['timestamp'],
                'datetime': order['datetime']
            }
            formatted_orders.append(formatted_order)
        
        logging.info(message)
        return {
            "success": True,
            "orders": formatted_orders,
            "count": len(formatted_orders),
            "message": message
        }
    except Exception as e:
        logging.error(f"Error fetching open orders: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to fetch open orders: {str(e)}"
        }

def get_order_status(order_id, symbol):
    """
    Get the status of a specific order.
    
    Args:
        order_id (str): The ID of the order to check
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT')
    
    Returns:
        dict: Information about the order including its current status
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Fetch the order
        order = client.fetch_order(order_id, symbol)
        
        # Format the order for better readability
        formatted_order = {
            'id': order['id'],
            'symbol': order['symbol'],
            'type': order['type'],
            'side': order['side'],
            'price': order['price'],
            'amount': order['amount'],
            'filled': order['filled'],
            'remaining': order['remaining'],
            'cost': order['cost'],
            'status': order['status'],
            'timestamp': order['timestamp'],
            'datetime': order['datetime']
        }
        
        message = f"Successfully retrieved status for order {order_id} ({symbol})"
        logging.info(message)
        return {
            "success": True,
            "order": formatted_order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error fetching order status: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to fetch order status: {str(e)}"
        }

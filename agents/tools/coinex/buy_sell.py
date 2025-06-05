from agents.tools.coinex.coinex_utils import get_coinex_client
import logging

def buy_limit(symbol, amount, price):
    """
    Place a limit buy order on CoinEx spot market.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT')
        amount (float): Amount of the base currency to buy
        price (float): Limit price for the order
    
    Returns:
        dict: Order information including order ID and status
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Place limit buy order
        order = client.create_order(
            symbol=symbol,
            type='limit',
            side='buy',
            amount=amount,
            price=price
        )
        
        message = f"Successfully placed limit buy order for {amount} {symbol.split('/')[0]} at price {price}"
        logging.info(message)
        return {
            "success": True,
            "order": order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error placing limit buy order: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to place limit buy order: {str(e)}"
        }

def buy_market(symbol, cost):
    """
    Place a market buy order on CoinEx spot market using cost amount.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT')
        cost (float): Amount of quote currency to spend (e.g., amount of USDT)
    
    Returns:
        dict: Order information including order ID and status
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # For market buy orders, we need to set createMarketBuyOrderRequiresPrice to False
        # and pass the cost in the amount parameter
        client.options['createMarketBuyOrderRequiresPrice'] = False
        
        # Place market buy order
        order = client.create_order(
            symbol=symbol,
            type='market',
            side='buy',
            amount=cost,  # This is the cost amount in quote currency
            price=None
        )
        
        message = f"Successfully placed market buy order with {cost} {symbol.split('/')[1]} (quote currency)"
        logging.info(message)
        return {
            "success": True,
            "order": order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error placing market buy order: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to place market buy order: {str(e)}"
        }

def sell_limit(symbol, amount, price):
    """
    Place a limit sell order on CoinEx spot market.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT')
        amount (float): Amount of the base currency to sell
        price (float): Limit price for the order
    
    Returns:
        dict: Order information including order ID and status
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Place limit sell order
        order = client.create_order(
            symbol=symbol,
            type='limit',
            side='sell',
            amount=amount,
            price=price
        )
        
        message = f"Successfully placed limit sell order for {amount} {symbol.split('/')[0]} at price {price}"
        logging.info(message)
        return {
            "success": True,
            "order": order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error placing limit sell order: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to place limit sell order: {str(e)}"
        }

def sell_market(symbol, amount):
    """
    Place a market sell order on CoinEx spot market.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT')
        amount (float): Amount of the base currency to sell
    
    Returns:
        dict: Order information including order ID and status
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Place market sell order
        order = client.create_order(
            symbol=symbol,
            type='market',
            side='sell',
            amount=amount,
            price=None
        )
        
        message = f"Successfully placed market sell order for {amount} {symbol.split('/')[0]}"
        logging.info(message)
        return {
            "success": True,
            "order": order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error placing market sell order: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to place market sell order: {str(e)}"
        }

from agents.tools.coinexFeature.coinex_utils import get_coinex_futures_client
import logging

def futures_set_leverage(symbol, leverage):
    """
    Set leverage for a symbol on CoinEx futures market.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
        leverage (float): Leverage value to set (e.g., 5 for 5x leverage)
    
    Returns:
        dict: Result of the leverage setting operation
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Set leverage
        result = client.set_leverage(leverage, symbol)
        
        message = f"Successfully set leverage to {leverage}x for {symbol}"
        logging.info(message)
        return {
            "success": True,
            "result": result,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error setting leverage: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to set leverage: {str(e)}"
        }

def futures_set_stop_loss(symbol, price, position_id=None):
    """
    Set or modify stop loss for an open position.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
        price (float): Stop loss price
        position_id (str, optional): ID of the position to set stop loss for
    
    Returns:
        dict: Order information for the stop loss order
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # If position_id is not provided, get the first open position for the symbol
        if not position_id:
            positions = client.fetch_positions(symbols=[symbol])
            if not positions:
                return {
                    "success": False,
                    "error": f"No open positions found for {symbol}",
                    "message": f"Failed to set stop loss: No open positions found for {symbol}"
                }
            position = positions[0]
            position_id = position.get('id')
            position_side = position.get('side')
            # Use contractSize (amount in base currency) instead of contracts
            position_amount = abs(position.get('contractSize', position.get('contracts', 0)))
        else:
            # Get position details
            position = client.fetch_position(position_id, symbol)
            if not position:
                return {
                    "success": False,
                    "error": f"Position {position_id} not found for {symbol}",
                    "message": f"Failed to set stop loss: Position {position_id} not found for {symbol}"
                }
            position_side = position.get('side')
            # Use contractSize (amount in base currency) instead of contracts
            position_amount = abs(position.get('contractSize', position.get('contracts', 0)))
        
        # Ensure amount meets minimum precision (round to 1 decimal place for CAKE)
        position_amount = round(position_amount, 1)
        
        # Determine side for stop loss order (opposite of position side)
        stop_side = 'sell' if position_side == 'long' else 'buy'
        
        # Create stop loss order
        order = client.create_order(
            symbol=symbol,
            type='stop',
            side=stop_side,
            amount=position_amount,
            price=price,
            params={'stopPrice': price, 'positionId': position_id, 'reduceOnly': True}
        )
        
        message = f"Successfully set stop loss at {price} for {position_side} position {position_id} on {symbol}"
        logging.info(message)
        return {
            "success": True,
            "order": order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error setting stop loss: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to set stop loss: {str(e)}"
        }

def futures_set_take_profit(symbol, price, position_id=None):
    """
    Set or modify take profit for an open position.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
        price (float): Take profit price
        position_id (str, optional): ID of the position to set take profit for
    
    Returns:
        dict: Order information for the take profit order
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # If position_id is not provided, get the first open position for the symbol
        if not position_id:
            positions = client.fetch_positions(symbols=[symbol])
            if not positions:
                return {
                    "success": False,
                    "error": f"No open positions found for {symbol}",
                    "message": f"Failed to set take profit: No open positions found for {symbol}"
                }
            position = positions[0]
            position_id = position.get('id')
            position_side = position.get('side')
            # Use contractSize (amount in base currency) instead of contracts
            position_amount = abs(position.get('contractSize', position.get('contracts', 0)))
        else:
            # Get position details
            position = client.fetch_position(position_id, symbol)
            if not position:
                return {
                    "success": False,
                    "error": f"Position {position_id} not found for {symbol}",
                    "message": f"Failed to set take profit: Position {position_id} not found for {symbol}"
                }
            position_side = position.get('side')
            # Use contractSize (amount in base currency) instead of contracts
            position_amount = abs(position.get('contractSize', position.get('contracts', 0)))
        
        # Ensure amount meets minimum precision (round to 1 decimal place for CAKE)
        position_amount = round(position_amount, 1)
        
        # Determine side for take profit order (opposite of position side)
        tp_side = 'sell' if position_side == 'long' else 'buy'
        
        # Create take profit order
        order = client.create_order(
            symbol=symbol,
            type='limit',
            side=tp_side,
            amount=position_amount,
            price=price,
            params={'positionId': position_id, 'reduceOnly': True}
        )
        
        message = f"Successfully set take profit at {price} for {position_side} position {position_id} on {symbol}"
        logging.info(message)
        return {
            "success": True,
            "order": order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error setting take profit: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to set take profit: {str(e)}"
        }

def futures_get_positions(symbol=None):
    """
    Get all open positions on CoinEx futures market, optionally filtered by symbol.
    
    Args:
        symbol (str, optional): Trading pair symbol (e.g., 'BTC/USDT:USDT'). If not provided, returns positions for all symbols.
    
    Returns:
        dict: Information about open positions
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Get positions - add explicit params for swap market
        if symbol:
            positions = client.fetch_positions(symbols=[symbol], params={'type': 'swap'})
            message = f"Successfully retrieved positions for {symbol}"
        else:
            positions = client.fetch_positions(params={'type': 'swap'})
            message = "Successfully retrieved all positions"
        
        # Filter out positions with zero contracts
        active_positions = [p for p in positions if p.get('contracts', 0) > 0]
        
        logging.info(message)
        return {
            "success": True,
            "positions": active_positions,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error retrieving positions: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to retrieve positions: {str(e)}"
        }

def futures_get_position_details(symbol, position_id=None):
    """
    Get detailed information about a specific position.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
        position_id (str, optional): ID of the position to get details for
    
    Returns:
        dict: Detailed information about the position
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        if position_id:
            # Get specific position
            position = client.fetch_position(position_id, symbol)
            if not position:
                return {
                    "success": False,
                    "error": f"Position {position_id} not found for {symbol}",
                    "message": f"Failed to get position details: Position {position_id} not found for {symbol}"
                }
            
            message = f"Successfully retrieved details for position {position_id} on {symbol}"
            logging.info(message)
            return {
                "success": True,
                "position": position,
                "message": message
            }
        else:
            # Get all positions for the symbol
            positions = client.fetch_positions(symbols=[symbol])
            active_positions = [p for p in positions if p.get('contracts', 0) > 0]
            
            if not active_positions:
                return {
                    "success": False,
                    "error": f"No open positions found for {symbol}",
                    "message": f"Failed to get position details: No open positions found for {symbol}"
                }
            
            message = f"Successfully retrieved all positions for {symbol}"
            logging.info(message)
            return {
                "success": True,
                "positions": active_positions,
                "message": message
            }
    except Exception as e:
        logging.error(f"Error retrieving position details: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to retrieve position details: {str(e)}"
        }

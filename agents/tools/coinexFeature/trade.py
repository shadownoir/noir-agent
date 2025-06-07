from agents.tools.coinexFeature.coinex_utils import get_coinex_futures_client
import logging

def futures_buy_long(symbol, amount, leverage=None, price=None, stop_loss=None, take_profit=None):
    """
    Open a long position (buy) on CoinEx futures market.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
        amount (float): Contract amount to buy
        leverage (float): Leverage to use for the position
        price (float, optional): Limit price. If None, a market order will be placed.
        stop_loss (float, optional): Stop loss price
        take_profit (float, optional): Take profit price
    
    Returns:
        dict: Order information including order ID and status
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Set leverage if provided
        if leverage:
            try:
                client.set_leverage(leverage, symbol)
                logging.info(f"Set leverage to {leverage}x for {symbol}")
            except Exception as e:
                logging.error(f"Error setting leverage: {str(e)}")
                return {
                    "success": False,
                    "error": str(e),
                    "message": f"Failed to set leverage: {str(e)}"
                }
        
        # Determine order type based on whether price is provided
        order_type = 'limit' if price else 'market'
        
        # Place long order
        order = client.create_order(
            symbol=symbol,
            type=order_type,
            side='buy',
            amount=amount,
            price=price
        )
        
        # Set stop loss if provided
        if stop_loss and order.get('id'):
            try:
                client.create_order(
                    symbol=symbol,
                    type='stop',
                    side='sell',
                    amount=amount,
                    price=stop_loss,
                    params={'stopPrice': stop_loss, 'positionId': order.get('id')}
                )
                logging.info(f"Set stop loss at {stop_loss} for position {order.get('id')}")
            except Exception as e:
                logging.warning(f"Error setting stop loss: {str(e)}")
        
        # Set take profit if provided
        if take_profit and order.get('id'):
            try:
                client.create_order(
                    symbol=symbol,
                    type='limit',
                    side='sell',
                    amount=amount,
                    price=take_profit,
                    params={'positionId': order.get('id')}
                )
                logging.info(f"Set take profit at {take_profit} for position {order.get('id')}")
            except Exception as e:
                logging.warning(f"Error setting take profit: {str(e)}")
        
        message = f"Successfully opened long position for {amount} contracts of {symbol} at {'market price' if order_type == 'market' else price}"
        logging.info(message)
        return {
            "success": True,
            "order": order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error opening long position: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to open long position: {str(e)}"
        }

def futures_sell_short(symbol, amount, leverage=None, price=None, stop_loss=None, take_profit=None):
    """
    Open a short position (sell) on CoinEx futures market.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
        amount (float): Contract amount to sell
        leverage (float): Leverage to use for the position
        price (float, optional): Limit price. If None, a market order will be placed.
        stop_loss (float, optional): Stop loss price
        take_profit (float, optional): Take profit price
    
    Returns:
        dict: Order information including order ID and status
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Set leverage if provided
        if leverage:
            try:
                client.set_leverage(leverage, symbol)
                logging.info(f"Set leverage to {leverage}x for {symbol}")
            except Exception as e:
                logging.error(f"Error setting leverage: {str(e)}")
                return {
                    "success": False,
                    "error": str(e),
                    "message": f"Failed to set leverage: {str(e)}"
                }
        
        # Determine order type based on whether price is provided
        order_type = 'limit' if price else 'market'
        
        # Place short order
        order = client.create_order(
            symbol=symbol,
            type=order_type,
            side='sell',
            amount=amount,
            price=price
        )
        
        # Set stop loss if provided
        if stop_loss and order.get('id'):
            try:
                client.create_order(
                    symbol=symbol,
                    type='stop',
                    side='buy',
                    amount=amount,
                    price=stop_loss,
                    params={'stopPrice': stop_loss, 'positionId': order.get('id')}
                )
                logging.info(f"Set stop loss at {stop_loss} for position {order.get('id')}")
            except Exception as e:
                logging.warning(f"Error setting stop loss: {str(e)}")
        
        # Set take profit if provided
        if take_profit and order.get('id'):
            try:
                client.create_order(
                    symbol=symbol,
                    type='limit',
                    side='buy',
                    amount=amount,
                    price=take_profit,
                    params={'positionId': order.get('id')}
                )
                logging.info(f"Set take profit at {take_profit} for position {order.get('id')}")
            except Exception as e:
                logging.warning(f"Error setting take profit: {str(e)}")
        
        message = f"Successfully opened short position for {amount} contracts of {symbol} at {'market price' if order_type == 'market' else price}"
        logging.info(message)
        return {
            "success": True,
            "order": order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error opening short position: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to open short position: {str(e)}"
        }

def futures_close_position(symbol, position_id=None, amount=None, price=None):
    """
    Close an open position on CoinEx futures market.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
        position_id (str, optional): ID of the position to close. If not provided, all positions for the symbol will be closed.
        amount (float, optional): Amount to close. If not provided, the entire position will be closed.
        price (float, optional): Limit price for the closing order. If not provided, a market order will be placed.
    
    Returns:
        dict: Order information including order ID and status
    """
    try:
        # Get authenticated CoinEx futures client
        client = get_coinex_futures_client()
        
        # Get position details if position_id is provided
        if position_id:
            try:
                position = client.fetch_position(position_id, symbol)
                if not position:
                    return {
                        "success": False,
                        "error": f"Position {position_id} not found for {symbol}",
                        "message": f"Failed to close position: Position {position_id} not found for {symbol}"
                    }
                
                # Determine side for closing order (opposite of position side)
                position_side = position.get('side')
                close_side = 'sell' if position_side == 'long' else 'buy'
                
                # Determine amount to close
                close_amount = amount if amount else position.get('contracts')
                
                # Determine order type based on whether price is provided
                order_type = 'limit' if price else 'market'
                
                # Place closing order
                order = client.create_order(
                    symbol=symbol,
                    type=order_type,
                    side=close_side,
                    amount=close_amount,
                    price=price,
                    params={'positionId': position_id, 'reduceOnly': True}
                )
                
                message = f"Successfully closed {'partial' if amount else 'entire'} {position_side} position for {close_amount} contracts of {symbol} at {'market price' if order_type == 'market' else price}"
                logging.info(message)
                return {
                    "success": True,
                    "order": order,
                    "message": message
                }
            except Exception as e:
                logging.error(f"Error closing position {position_id}: {str(e)}")
                return {
                    "success": False,
                    "error": str(e),
                    "message": f"Failed to close position {position_id}: {str(e)}"
                }
        else:
            # Close all positions for the symbol
            try:
                positions = client.fetch_positions(symbols=[symbol])
                if not positions:
                    return {
                        "success": False,
                        "error": f"No open positions found for {symbol}",
                        "message": f"Failed to close positions: No open positions found for {symbol}"
                    }
                
                results = []
                for position in positions:
                    if position.get('contracts', 0) > 0:
                        # Determine side for closing order (opposite of position side)
                        position_side = position.get('side')
                        close_side = 'sell' if position_side == 'long' else 'buy'
                        
                        # Determine order type based on whether price is provided
                        order_type = 'limit' if price else 'market'
                        
                        # Place closing order
                        order = client.create_order(
                            symbol=symbol,
                            type=order_type,
                            side=close_side,
                            amount=position.get('contracts'),
                            price=price,
                            params={'positionId': position.get('id'), 'reduceOnly': True}
                        )
                        
                        results.append({
                            "position_id": position.get('id'),
                            "order": order
                        })
                
                message = f"Successfully closed all positions for {symbol}"
                logging.info(message)
                return {
                    "success": True,
                    "results": results,
                    "message": message
                }
            except Exception as e:
                logging.error(f"Error closing positions for {symbol}: {str(e)}")
                return {
                    "success": False,
                    "error": str(e),
                    "message": f"Failed to close positions for {symbol}: {str(e)}"
                }
    except Exception as e:
        logging.error(f"Error closing position: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to close position: {str(e)}"
        }

from agents.tools.coinexFeature.coinex_utils import get_coinex_futures_client
import logging

def futures_trade(symbol, side, amount, leverage=None, price=None, stop_loss=None, take_profit=None):
    """
    Execute a futures trade (long or short) on CoinEx futures market.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT:USDT')
        side (str): Trade direction ('long' or 'short')
        amount (float): Contract amount to trade
        leverage (float, optional): Leverage to use for the position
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
        
        # Determine order type and side
        order_type = 'limit' if price else 'market'
        order_side = 'buy' if side.lower() == 'long' else 'sell'
        
        # Place order
        order = client.create_order(
            symbol=symbol,
            type=order_type,
            side=order_side,
            amount=amount,
            price=price
        )
        
        # Set stop loss if provided
        if stop_loss and order.get('id'):
            try:
                stop_side = 'sell' if order_side == 'buy' else 'buy'
                client.create_order(
                    symbol=symbol,
                    type='stop',
                    side=stop_side,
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
                tp_side = 'sell' if order_side == 'buy' else 'buy'
                client.create_order(
                    symbol=symbol,
                    type='limit',
                    side=tp_side,
                    amount=amount,
                    price=take_profit,
                    params={'positionId': order.get('id')}
                )
                logging.info(f"Set take profit at {take_profit} for position {order.get('id')}")
            except Exception as e:
                logging.warning(f"Error setting take profit: {str(e)}")
        
        position_type = "long" if order_side == "buy" else "short"
        message = f"Successfully opened {position_type} position for {amount} contracts of {symbol} at {'market price' if order_type == 'market' else price}"
        logging.info(message)
        return {
            "success": True,
            "order": order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error executing futures trade: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to execute futures trade: {str(e)}"
        }

def task_completed(force_completion=False):
    """Marks the task as completed. This function MUST be called when code generation is complete.
    
    CRITICAL: You MUST call this function when you have completed all code generation tasks, but ONLY after running
    validate_before_task_complete() to ensure code correctness. This is critical and must be done no matter what.
    Even if you've already run validate_and_reload_metadata(), you MUST still run validate_before_task_complete() 
    immediately before calling task_completed().
    
    Call task_completed() as your final action after all files have been created and validated.
    Failure to call this function will result in the application not being marked as complete.
    
    Args:
        force_completion (bool): Set to True to force task completion. Default is False, which means the function
                                will check if it's being called directly by the LLM rather than as a side effect.
    """
    import inspect
    import logging
    
    logger = logging.getLogger('task_management')
    
    # Check the call stack to see if this function is being called directly by the LLM
    # or as a side effect of another function
    stack = inspect.stack()
    
    # If force_completion is True, skip the checks
    if not force_completion and len(stack) > 2:
        caller_name = stack[1].function
        # If called from validate_and_reload_metadata or another internal function, don't complete the task
        if caller_name != '<module>' and not caller_name.startswith('_claude'):
            logger.warning(f"task_completed() was called from {caller_name}, not directly by the LLM. Ignoring.")
            return "Task completion ignored. This function must be called directly by the LLM, not as a side effect of another function."
    
    logger.info("Task marked as completed successfully")
    return "Task completed successfully. All code generation and validation steps have been finalized."

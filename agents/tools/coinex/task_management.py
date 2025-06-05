from agents.tools.coinex.coinex_utils import get_coinex_client
import logging

def buy_spot(symbol, amount, price=None, is_cost=False):
    """
    Buy a cryptocurrency on CoinEx spot market.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT')
        amount (float): For limit orders: amount of the base currency to buy.
                       For market orders: if is_cost=True, this is the cost amount in quote currency.
                                          if is_cost=False, price must be provided for market orders.
        price (float, optional): Limit price. If None and is_cost=True, a market order will be placed using amount as cost.
        is_cost (bool, optional): If True, the amount parameter represents the cost (quote currency) for market buy orders.
    
    Returns:
        dict: Order information including order ID and status
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Determine order type based on whether price is provided
        order_type = 'limit' if price else 'market'
        
        # Handle market buy orders specially
        if order_type == 'market' and is_cost:
            # For market buy orders, we need to set createMarketBuyOrderRequiresPrice to False
            # and pass the cost in the amount parameter
            client.options['createMarketBuyOrderRequiresPrice'] = False
            order = client.create_order(
                symbol=symbol,
                type=order_type,
                side='buy',
                amount=amount,  # This is the cost amount in quote currency
                price=None
            )
            message = f"Successfully placed market buy order with {amount} {symbol.split('/')[1]} (quote currency)"
        else:
            # For limit orders or market orders with price
            if order_type == 'market' and not price:
                return {
                    "success": False,
                    "error": "For market buy orders, either provide a price or set is_cost=True",
                    "message": "Failed to place buy order: missing required parameters"
                }
            
            order = client.create_order(
                symbol=symbol,
                type=order_type,
                side='buy',
                amount=amount,
                price=price
            )
            message = f"Successfully placed {'market' if order_type == 'market' else 'limit'} buy order for {amount} {symbol.split('/')[0]} at {'market price' if order_type == 'market' else price}"
        
        logging.info(message)
        return {
            "success": True,
            "order": order,
            "message": message
        }
    except Exception as e:
        logging.error(f"Error placing buy order: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to place buy order: {str(e)}"
        }

def sell_spot(symbol, amount, price=None):
    """
    Sell a cryptocurrency on CoinEx spot market.
    
    Args:
        symbol (str): Trading pair symbol (e.g., 'BTC/USDT')
        amount (float): Amount of the base currency to sell
        price (float, optional): Limit price. If None, a market order will be placed.
    
    Returns:
        dict: Order information including order ID and status
    """
    try:
        # Get authenticated CoinEx client
        client = get_coinex_client()
        
        # Determine order type based on whether price is provided
        order_type = 'limit' if price else 'market'
        
        # Place sell order
        order = client.create_order(
            symbol=symbol,
            type=order_type,
            side='sell',
            amount=amount,
            price=price
        )
        
        logging.info(f"Successfully placed sell order for {amount} {symbol.split('/')[0]} at {'market price' if not price else price}")
        return {
            "success": True,
            "order": order,
            "message": f"Successfully placed sell order for {amount} {symbol.split('/')[0]} at {'market price' if not price else price}"
        }
    except Exception as e:
        logging.error(f"Error placing sell order: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to place sell order: {str(e)}"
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

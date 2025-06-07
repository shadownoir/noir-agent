import os
import ccxt
from dotenv import load_dotenv

def get_coinex_futures_client():
    """
    Create and return an authenticated CoinEx futures client using CCXT.
    
    Returns:
        ccxt.coinex.coinex: Authenticated CoinEx futures client instance
    """
    # Load environment variables from .env file
    load_dotenv()
    
    # Get API credentials from environment variables
    api_key = os.getenv('COINEX_API_KEY')
    api_secret = os.getenv('COINEX_SECRET_KEY')
    
    if not api_key or not api_secret:
        raise ValueError("COINEX_API_KEY and COINEX_SECRET_KEY must be set in the .env file")
    
    # Initialize CoinEx client with API credentials
    client = ccxt.coinex({
        'apiKey': api_key,
        'secret': api_secret,
        'enableRateLimit': True,  # Prevent rate limit errors
        'options': {
            'defaultType': 'swap',  # Set to futures/swap market
        }
    })
    
    return client

import os
import ccxt
from dotenv import load_dotenv
from pathlib import Path

def get_coinex_futures_client():
    """
    Create and return an authenticated CoinEx futures client using CCXT.
    
    Returns:
        ccxt.coinex.coinex: Authenticated CoinEx futures client instance
    """
    # Load environment variables from .env file
    # Get the project root directory (3 levels up from this file)
    project_root = Path(__file__).parent.parent.parent.parent
    env_path = project_root / '.env'
    load_dotenv(dotenv_path=env_path)
    
    # Get API credentials from environment variables
    # CoinEx uses 'access_id' and 'secret_key' as parameter names
    access_id = os.getenv('COINEX_API_KEY', '').strip()
    secret_key = os.getenv('COINEX_SECRET_KEY', '').strip()
    
    if not access_id or not secret_key:
        raise ValueError(f"COINEX_API_KEY and COINEX_SECRET_KEY must be set in the .env file at {env_path}")
    
    # Initialize CoinEx client with API credentials
    # CCXT maps 'apiKey' to CoinEx's 'access_id' and 'secret' to 'secret_key'
    client = ccxt.coinex({
        'apiKey': access_id,
        'secret': secret_key,
        'enableRateLimit': True,  # Prevent rate limit errors
        'options': {
            'defaultType': 'swap',  # Set to futures/swap market
        }
    })
    
    return client

from agents.persona.coinex_persona import get_coinex_trader_base_prompt
from agents.persona.coinex_future_persona import get_coinex_future_trader_base_prompt
from agents import AGENT_CONFIG, AGENT_COINEX, AGENT_COINEX_FUTURE

def get_system_prompt():
    """Return the system prompt for the complete application builder, including builtin docs."""
    
    # Determine which agent to use
    selected_agent = AGENT_CONFIG['agent']
    
    # Log which agent is being used
    border = '-' * 50
    print(f"\n{border}")
    print(f"Selected Agent: {selected_agent}")
    print(f"{border}\n")
    
    # Return the appropriate prompt based on the selected agent
    if selected_agent == AGENT_COINEX['name']:
        return get_coinex_trader_base_prompt()
    if selected_agent == AGENT_COINEX_FUTURE['name']:
        return get_coinex_future_trader_base_prompt()
    else:
        # Default is coder agent
        print(f"Warning: Unknown agent '{selected_agent}', defaulting to {AGENT_COINEX['name']}")
        return get_coinex_trader_base_prompt()
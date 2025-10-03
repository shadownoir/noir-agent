"""
Model configuration for the Coder Agent.

This module provides a way to configure which Anthropic model to use for different tasks
and tools without modifying the existing codebase.
"""

# Available models
MODELS = {
    "default": "claude-sonnet-4-5-20250929",  # Default model (Haiku)
    "basic": "claude-sonnet-4-5-20250929",
    "advanced": "claude-sonnet-4-5-20250929"   # Sonnet 3.7 model (Sonnet)
}

# Model-specific max token configurations
MODEL_MAX_TOKENS = {
    "claude-sonnet-4-5-20250929": 8192,  # Default max tokens for Haiku
}

# Model-specific pricing information (cost per 1000 tokens)
MODEL_PRICING = {
    # Format: "model_name": {
    #     "base_input": cost_per_1k_base_input_tokens,
    #     "cache_writes": cost_per_1k_cache_write_tokens,
    #     "cache_hits": cost_per_1k_cache_hit_tokens,
    #     "output": cost_per_1k_output_tokens
    # }
    
    # Claude 3.5 Haiku
    "claude-3-5-haiku-20241022": {
        "base_input": 0.0008,  # $0.80 per million tokens
        "cache_writes": 0.001,  # $1 per million tokens
        "cache_hits": 0.00008, # $0.08 per million tokens
        "output": 0.004       # $4 per million tokens
    },

    # Default pricing (fallback to Claude 3.5 Haiku if model not found)
    "default": {
        "base_input": 0.0008,  # $0.80 per million tokens
        "cache_writes": 0.001,  # $1 per million tokens
        "cache_hits": 0.00008, # $0.08 per million tokens
        "output": 0.004       # $4 per million tokens
    }
}

# Task type definitions with their associated keywords and model mappings
TASK_TYPES = {
    "tool_execution": {
        "keywords": ["execute", "run", "tool", "utility"],
        "model": "default"  # Use Haiku for tool execution
    }
}

# Create the TASK_MODEL_MAPPING from the TASK_TYPES for backward compatibility
TASK_MODEL_MAPPING = {task_type: config["model"] for task_type, config in TASK_TYPES.items()}

# Tool-specific model mapping
# This allows specifying which model to use for specific tools
TOOL_MODEL_MAPPING = {
    "create_file": "default",
}

# Add more tool-specific mappings as needed

def get_model_for_task(task_type):
    """
    Get the appropriate model name for a specific task type.
    
    Args:
        task_type (str): The type of task being performed
        
    Returns:
        str: The model name to use for this task
    """
    # Get the model key from the mapping, defaulting to "default" if not found
    model_key = TASK_MODEL_MAPPING.get(task_type, "default")
    # Return the actual model name
    return MODELS.get(model_key, MODELS["default"])

def get_model_for_tool(tool_name):
    """
    Get the appropriate model name for a specific tool.
    
    Args:
        tool_name (str): The name of the tool being used
        
    Returns:
        str: The model name to use for this tool
    """
    # Get the model key from the tool mapping, defaulting to "default" if not found
    model_key = TOOL_MODEL_MAPPING.get(tool_name, "default")
    # Return the actual model name
    return MODELS.get(model_key, MODELS["default"])

def get_default_model():
    """
    Get the default model name.
    
    Returns:
        str: The default model name
    """
    return MODELS["default"]

def get_advanced_model():
    """
    Get the advanced model name.
    
    Returns:
        str: The advanced model name
    """
    return MODELS["advanced"]

def get_max_tokens_for_model(model_name):
    """
    Get the appropriate max tokens value for a specific model.
    
    Args:
        model_name (str): The name of the model
        
    Returns:
        int: The max tokens value for this model
    """
    # Get the max tokens from the mapping, defaulting to 8192 if not found
    return MODEL_MAX_TOKENS.get(model_name, 8192)


def get_model_pricing(model_name):
    """
    Get the pricing information for a specific model.
    
    Args:
        model_name (str): The name of the model
        
    Returns:
        dict: A dictionary containing 'input' and 'output' pricing per 1000 tokens
    """
    # Get the pricing from the mapping, defaulting to the default pricing if not found
    return MODEL_PRICING.get(model_name, MODEL_PRICING["default"])

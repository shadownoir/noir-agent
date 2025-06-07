import os
import json
import logging
from typing import Dict, List, Optional, Any, Union
import google.generativeai as genai
from google.generativeai.types import content_types
from google.generativeai.types.generation_types import GenerationConfig

# Configure logging
logger = logging.getLogger('google_llm_provider')

# Import model selector if available, otherwise use a fallback mechanism
try:
    from agents.base_agent.model_config import get_model_for_tool, get_model_for_task, get_default_model, get_max_tokens_for_model
    model_config_available = True
except ImportError:
    model_config_available = False
    # Fallback if model_config is not available
    def get_model_for_tool(tool_name):
        return MODEL_NAME
    def get_model_for_task(task_type):
        return MODEL_NAME
    def get_default_model():
        return MODEL_NAME
    def get_max_tokens_for_model(model_name):
        return 8192  # Default max tokens value

# Configuration
MODEL_NAME = os.environ.get('GOOGLE_MODEL', 'gemini-1.5-pro')  # Default model
GOOGLE_API_KEY = os.environ.get('GOOGLE_API_KEY', '')  # API key should be set in environment variables

# Initialize Google AI client
genai.configure(api_key=GOOGLE_API_KEY)


class GoogleAI:
    """A wrapper around the Google AI client for tool calling capabilities.
    
    This implementation provides:
    1. Direct access to Google's Gemini models
    2. Tool calling support
    3. Usage tracking for API calls
    """
    
    def __init__(self):
        """Initialize the Google AI client."""
        self.client = genai
        self.usage_stats = {
            "total_requests": 0,
            "input_tokens": 0,
            "output_tokens": 0
        }
    
    def messages(self, **kwargs):
        """Send a message to Google AI with tool calling support.
        
        Args:
            **kwargs: All arguments to pass to the Google AI client
            
        Returns:
            The model's response
        """
        # Extract parameters
        messages = kwargs.get("messages", [])
        system = kwargs.get("system", "")
        tools = kwargs.get("tools", [])
        model = kwargs.get("model", MODEL_NAME)
        max_tokens = kwargs.get("max_tokens", None)
        temperature = kwargs.get("temperature", 0.7)
        
        # Track usage
        self.usage_stats["total_requests"] += 1
        
        # Convert messages to Google AI format
        google_messages = self._convert_messages_to_google_format(messages)
        
        # Create generation config
        generation_config = GenerationConfig(
            temperature=temperature,
            max_output_tokens=max_tokens if max_tokens else None,
        )
        
        # Initialize the model
        model_instance = self.client.GenerativeModel(
            model_name=model,
            generation_config=generation_config,
            tools=self._convert_tools_to_google_format(tools) if tools else None
        )
        
        # Add system prompt if provided
        if system:
            google_messages.insert(0, {"role": "user", "parts": [system]})
        
        # Send the request
        try:
            response = model_instance.generate_content(google_messages)
            
            # Update token usage if available
            if hasattr(response, "usage_metadata"):
                if hasattr(response.usage_metadata, "prompt_token_count"):
                    self.usage_stats["input_tokens"] += response.usage_metadata.prompt_token_count
                if hasattr(response.usage_metadata, "candidates_token_count"):
                    self.usage_stats["output_tokens"] += response.usage_metadata.candidates_token_count
            
            # Convert response to a format compatible with the rest of the system
            return self._convert_google_response_to_standard_format(response)
            
        except Exception as e:
            logger.error(f"Error calling Google AI: {e}")
            # Return a minimal error response
            return {
                "content": [{"type": "text", "text": f"Error: {str(e)}"}],
                "role": "assistant",
                "model": model,
                "id": "error",
                "usage": {"input_tokens": 0, "output_tokens": 0}
            }
    
    def _convert_messages_to_google_format(self, messages):
        """Convert messages from standard format to Google AI format.
        
        Args:
            messages: List of messages in standard format
            
        Returns:
            List of messages in Google AI format
        """
        google_messages = []
        
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", [])
            
            # Map roles
            google_role = "user" if role == "user" else "model"
            
            # Handle content
            google_parts = []
            
            if isinstance(content, str):
                google_parts.append(content)
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, str):
                        google_parts.append(block)
                    elif isinstance(block, dict):
                        block_type = block.get("type", "")
                        
                        if block_type == "text":
                            google_parts.append(block.get("text", ""))
                        elif block_type == "tool_use":
                            # Tool calls will be handled separately
                            function_call = {
                                "name": block.get("name", ""),
                                "args": block.get("input", {})
                            }
                            google_parts.append(content_types.FunctionCall(**function_call))
                        elif block_type == "tool_result":
                            # Tool results need to be formatted as function responses
                            function_response = {
                                "name": block.get("name", ""),
                                "response": block.get("content", {})
                            }
                            google_parts.append(content_types.FunctionResponse(**function_response))
            
            google_messages.append({"role": google_role, "parts": google_parts})
        
        return google_messages
    
    def _convert_tools_to_google_format(self, tools):
        """Convert tools from standard format to Google AI format.
        
        Args:
            tools: List of tools in standard format
            
        Returns:
            List of tools in Google AI format
        """
        google_tools = []
        
        for tool in tools:
            function_info = tool.get("function", {})
            
            google_tool = {
                "function_declarations": [
                    {
                        "name": function_info.get("name", ""),
                        "description": function_info.get("description", ""),
                        "parameters": function_info.get("parameters", {})
                    }
                ]
            }
            
            google_tools.append(google_tool)
        
        return google_tools
    
    def _convert_google_response_to_standard_format(self, response):
        """Convert Google AI response to standard format.
        
        Args:
            response: Response from Google AI
            
        Returns:
            Response in standard format
        """
        standard_response = {
            "role": "assistant",
            "model": response.model,
            "id": "google_response",
            "content": [],
            "usage": {
                "input_tokens": getattr(response.usage_metadata, "prompt_token_count", 0) if hasattr(response, "usage_metadata") else 0,
                "output_tokens": getattr(response.usage_metadata, "candidates_token_count", 0) if hasattr(response, "usage_metadata") else 0
            }
        }
        
        # Extract content
        if hasattr(response, "candidates") and response.candidates:
            for candidate in response.candidates:
                if hasattr(candidate, "content") and candidate.content:
                    for part in candidate.content.parts:
                        if isinstance(part, str):
                            standard_response["content"].append({"type": "text", "text": part})
                        elif hasattr(part, "function_call"):
                            # Handle tool calls
                            standard_response["content"].append({
                                "type": "tool_use",
                                "id": f"tool_{len(standard_response['content'])}",
                                "name": part.function_call.name,
                                "input": part.function_call.args
                            })
        
        return standard_response
    
    def get_usage_stats(self):
        """Get the current usage statistics."""
        return self.usage_stats
    
    def reset_usage_stats(self):
        """Reset the usage statistics."""
        self.usage_stats = {
            "total_requests": 0,
            "input_tokens": 0,
            "output_tokens": 0
        }


# Initialize client
google_ai_client = GoogleAI()


def get_client():
    """Return the initialized Google AI client."""
    return google_ai_client


# Cache for model selection to avoid redundant calls
_model_selection_cache = {}

def get_model_name(task_type=None, tool_name=None):
    """
    Return the appropriate model name for the given task type or tool.
    
    Args:
        task_type (str, optional): The type of task being performed
        tool_name (str, optional): The name of the tool being used
        
    Returns:
        str: The model name to use
    """
    # Create a cache key based on the inputs
    cache_key = f"{tool_name}:{task_type}"
    
    # Check if we've already determined the model for this combination
    if cache_key in _model_selection_cache:
        return _model_selection_cache[cache_key]
    
    # Tool-specific model selection takes precedence over task-based selection
    if tool_name:
        model_name = get_model_for_tool(tool_name)
    elif task_type:
        model_name = get_model_for_task(task_type)
    else:
        model_name = get_default_model()
    
    # Log the selected model (only on first selection)
    logger.info(f"Selected model: {model_name}")
    
    # Cache the result
    _model_selection_cache[cache_key] = model_name
    
    return model_name


# Cache for max tokens to avoid redundant calculations
_max_tokens_cache = {}

def get_max_tokens(model_name=None):
    """
    Return the appropriate max tokens value for the given model.
    
    Args:
        model_name (str, optional): The name of the model
        
    Returns:
        int: The max tokens value to use
    """
    if not model_name:
        model_name = get_default_model()
    
    # Check if we've already calculated max tokens for this model
    if model_name in _max_tokens_cache:
        return _max_tokens_cache[model_name]
    
    if model_config_available:
        max_tokens = get_max_tokens_for_model(model_name)
    else:
        # Fallback if model_config is not available
        # Default token limits for Google models
        if "gemini-1.5-pro" in model_name:
            max_tokens = 8192
        elif "gemini-1.5-flash" in model_name:
            max_tokens = 8192
        else:
            max_tokens = 4096
    
    # Log the max tokens value (only on first calculation)
    logger.info(f"Using max_tokens: {max_tokens} for model: {model_name}")
    
    # Cache the result
    _max_tokens_cache[model_name] = max_tokens
    
    return max_tokens


def reset_usage_stats():
    """
    Reset the usage statistics. This should be called when starting a new session.
    """
    client = get_client()
    if client:
        logger.info("Resetting usage statistics")
        client.reset_usage_stats()
        return True
    return False

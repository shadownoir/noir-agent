import os
import json
import hashlib
import logging
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timedelta
from pathlib import Path
from anthropic import Anthropic
from anthropic.types import ContentBlock, Message, MessageParam, ToolUseBlock

# Configure logging
logger = logging.getLogger('llm_provider')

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
MODEL_NAME = os.environ.get('ANTHROPIC_MODEL', 'claude-3-7-sonnet-20250219')  # Default model
ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')  # API key should be set in environment variables
CACHE_DIR = os.environ.get('ANTHROPIC_CACHE_DIR', os.path.join(os.path.dirname(os.path.dirname(__file__)), 'cache'))
# Enable batch tool calls by default
ENABLE_BATCH_TOOL_CALLS = os.environ.get('ENABLE_BATCH_TOOL_CALLS', 'True').lower() in ('true', '1', 't')

# Ensure cache directory exists
os.makedirs(CACHE_DIR, exist_ok=True)

# Initialize Anthropic client
anthropic_client = Anthropic(api_key=ANTHROPIC_API_KEY)


class CachedAnthropic:
    """A wrapper around the Anthropic client that adds prompt caching capabilities.
    
    This implementation provides:
    1. Local file-based caching for development and testing
    2. Checkpoint-based caching using Anthropic's cache_control parameter
    3. Usage tracking for cache hits and misses
    
    Caching is particularly useful for:
    - Prompts with many examples
    - Large amounts of context or background information
    - Repetitive tasks with consistent instructions
    - Long multi-turn conversations
    """
    
    def __init__(self, client=None, cache_dir=CACHE_DIR, ttl_minutes=60):
        """Initialize the cached Anthropic client.
        
        Args:
            client: An existing Anthropic client instance. If None, creates a new one.
            cache_dir: Directory to store cache files
            ttl_minutes: Time-to-live for cache entries in minutes
        """
        self.client = client or Anthropic(api_key=ANTHROPIC_API_KEY)
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.ttl_minutes = ttl_minutes
        self.usage_stats = {
            "cache_hits": 0,
            "cache_misses": 0,
            "cache_writes": 0,
            "total_requests": 0,
            "cache_read_tokens": 0,
            "cache_creation_tokens": 0,
            "input_tokens": 0,
            "output_tokens": 0
        }
    
    def _generate_cache_key(self, messages, system=None, tools=None, max_tokens=None, temperature=None):
        """Generate a unique cache key based on the request parameters.
        
        Args:
            messages: The conversation messages
            system: The system prompt
            tools: Any tools provided to the model
            max_tokens: Maximum tokens in the response
            temperature: Temperature setting
            
        Returns:
            A string hash that uniquely identifies this request
        """
        # Create a simplified representation for hashing
        # Only include essential parts of messages to reduce serialization overhead
        simplified_messages = []
        for msg in messages:
            simplified_msg = {"role": msg.get("role", "")}
            content = msg.get("content", [])
            
            # Handle different content formats efficiently
            if isinstance(content, list):
                # Only include text content and tool calls/results for cache key
                simplified_content = []
                for block in content:
                    if isinstance(block, dict):
                        if block.get("type") == "text":
                            simplified_content.append({"type": "text", "text": block.get("text", "")})
                        elif block.get("type") == "tool_use":
                            simplified_content.append({
                                "type": "tool_use",
                                "name": block.get("name", ""),
                                "input": block.get("input", {})
                            })
                        elif block.get("type") == "tool_result":
                            simplified_content.append({
                                "type": "tool_result",
                                "tool_use_id": block.get("tool_use_id", ""),
                                "content": block.get("content", "")
                            })
                simplified_msg["content"] = simplified_content
            elif isinstance(content, str):
                simplified_msg["content"] = content
            
            simplified_messages.append(simplified_msg)
        
        # Create a dictionary with only the essential parameters
        cache_dict = {
            "messages": simplified_messages,
            "system": system,
            # Only include tool names and their parameters, not full definitions
            "tools": [{"name": t.get("name"), "parameters": t.get("parameters", {}).get("properties", {})} for t in tools] if tools else None,
            "temperature": temperature
        }
        
        # Convert to a stable JSON string and hash it
        try:
            cache_json = json.dumps(cache_dict, sort_keys=True)
            return hashlib.md5(cache_json.encode()).hexdigest()
        except TypeError:
            # Fallback for non-serializable objects
            return hashlib.md5(str(hash(frozenset(str(messages) + str(system) + str(temperature)))).encode()).hexdigest()
    
    def _get_cache_path(self, cache_key):
        """Get the file path for a cache entry."""
        return self.cache_dir / f"{cache_key}.json"
    
    def _is_cache_valid(self, cache_path):
        """Check if a cache entry is still valid based on TTL."""
        if not cache_path.exists():
            return False
            
        # Check if the cache entry is expired
        modified_time = datetime.fromtimestamp(cache_path.stat().st_mtime)
        return datetime.now() - modified_time < timedelta(minutes=self.ttl_minutes)
    
    def _serialize_response(self, response):
        """Convert an Anthropic response object to a serializable format."""
        # Extract the relevant fields from the response
        serialized = {}
        
        # Handle common attributes
        if hasattr(response, 'id'):
            serialized['id'] = response.id
        if hasattr(response, 'type'):
            serialized['type'] = response.type
        if hasattr(response, 'role'):
            serialized['role'] = response.role
        if hasattr(response, 'model'):
            serialized['model'] = response.model
        if hasattr(response, 'stop_reason'):
            serialized['stop_reason'] = response.stop_reason
        if hasattr(response, 'stop_sequence'):
            serialized['stop_sequence'] = response.stop_sequence
            
        # Handle content blocks
        if hasattr(response, 'content'):
            serialized_content = []
            for block in response.content:
                if hasattr(block, 'type') and block.type == 'text':
                    serialized_content.append({
                        'type': 'text',
                        'text': block.text
                    })
                elif hasattr(block, 'type') and block.type == 'tool_use':
                    serialized_content.append({
                        'type': 'tool_use',
                        'id': block.id if hasattr(block, 'id') else None,
                        'name': block.name,
                        'input': block.input
                    })
                # Add other block types as needed
            serialized['content'] = serialized_content
            
        # Handle usage statistics
        if hasattr(response, 'usage'):
            usage = {}
            if hasattr(response.usage, 'input_tokens'):
                usage['input_tokens'] = response.usage.input_tokens
            if hasattr(response.usage, 'output_tokens'):
                usage['output_tokens'] = response.usage.output_tokens
            if hasattr(response.usage, 'cache_creation_input_tokens'):
                usage['cache_creation_input_tokens'] = response.usage.cache_creation_input_tokens
            if hasattr(response.usage, 'cache_read_input_tokens'):
                usage['cache_read_input_tokens'] = response.usage.cache_read_input_tokens
            serialized['usage'] = usage
            
        return serialized
        
    def _save_to_cache(self, cache_key, response):
        """Save a response to the cache."""
        cache_path = self._get_cache_path(cache_key)
        
        try:
            # Convert response to a serializable format
            serialized_response = self._serialize_response(response)
            
            cache_data = {
                "response": serialized_response,
                "timestamp": datetime.now().isoformat()
            }
            
            with open(cache_path, 'w') as f:
                json.dump(cache_data, f)
                
            self.usage_stats["cache_writes"] += 1
            
            # Update token usage stats if available
            if hasattr(response, "usage") and response.usage:
                if hasattr(response.usage, "cache_creation_input_tokens"):
                    self.usage_stats["cache_creation_tokens"] += response.usage.cache_creation_input_tokens
        except Exception as e:
            # Log the error but don't crash
            print(f"Error saving to cache: {str(e)}")
            # Continue execution without caching
    
    def _deserialize_response(self, serialized):
        """Convert a serialized response back to an Anthropic-like response object."""
        # Create a simple object that mimics the Anthropic response structure
        class MockResponse:
            pass
            
        response = MockResponse()
        
        # Set all the attributes from the serialized data
        for key, value in serialized.items():
            if key == 'content':
                # Handle content blocks specially
                content_blocks = []
                for block_data in value:
                    block = MockResponse()
                    for block_key, block_value in block_data.items():
                        setattr(block, block_key, block_value)
                    content_blocks.append(block)
                setattr(response, 'content', content_blocks)
            elif key == 'usage':
                # Handle usage statistics
                usage = MockResponse()
                for usage_key, usage_value in value.items():
                    setattr(usage, usage_key, usage_value)
                setattr(response, 'usage', usage)
            else:
                # Set simple attributes directly
                setattr(response, key, value)
                
        return response
    
    def _load_from_cache(self, cache_key):
        """Load a response from the cache."""
        cache_path = self._get_cache_path(cache_key)
        
        if not self._is_cache_valid(cache_path):
            return None
            
        try:
            with open(cache_path, 'r') as f:
                cache_data = json.load(f)
                self.usage_stats["cache_hits"] += 1
                
                # Deserialize the response
                serialized_response = cache_data["response"]
                return self._deserialize_response(serialized_response)
        except Exception as e:
            # Log the error but don't crash
            print(f"Error loading from cache: {str(e)}")
            # Invalid cache file or deserialization error
            return None
    
    def messages(self, **kwargs) -> Message:
        """Send a message to Claude with caching support.
        
        This method wraps the Anthropic client's messages.create method and adds caching.
        
        Args:
            **kwargs: All arguments to pass to the Anthropic client's messages.create method
            
            Additional kwargs specific to this wrapper:
            - use_cache: Whether to use caching (defaults to True)
            - cache_breakpoint: Index of the message to use as cache breakpoint
            - enable_batch_tool_calls: Whether to enable batch tool calls (defaults to global setting)
            
        Returns:
            The model's response
        """
        self.usage_stats["total_requests"] += 1
        
        # Extract parameters from kwargs
        messages = kwargs.get('messages', [])
        system = kwargs.get('system', None)
        tools = kwargs.get('tools', None)
        max_tokens = kwargs.get('max_tokens', None)
        temperature = kwargs.get('temperature', None)
        
        # Extract caching-specific parameters
        use_cache = kwargs.pop('use_cache', True)
        cache_breakpoint = kwargs.pop('cache_breakpoint', None)
        enable_batch_tool_calls = kwargs.pop('enable_batch_tool_calls', ENABLE_BATCH_TOOL_CALLS)
        
        # If batch tool calls are enabled, modify the tool_choice parameter
        if enable_batch_tool_calls and tools and len(tools) > 0:
            # Set tool_choice to allow multiple tool calls
            kwargs['tool_choice'] = {"type": "any"}
            
            # Check if any messages contain tool results
            has_tool_results = False
            for msg in messages:
                if msg.get('role') == 'user' and 'content' in msg and isinstance(msg['content'], list):
                    for content_block in msg['content']:
                        if isinstance(content_block, dict) and content_block.get('type') == 'tool_result':
                            has_tool_results = True
                            break
                if has_tool_results:
                    break
            
            # If there are tool results, we need to ensure the model knows it can make multiple tool calls
            if has_tool_results and system:
                # Add a hint to the system prompt about batch tool calls if not already present
                batch_hint = "You can call multiple tools in a single response when appropriate."
                if batch_hint not in system:
                    kwargs['system'] = system + "\n\n" + batch_hint
        
        # If caching is disabled, pass through to the client
        if not use_cache:
            return self.client.messages.create(**kwargs)
        
        # Try to get from local cache first
        cache_key = self._generate_cache_key(messages, system, tools, max_tokens, temperature)
        cached_response = self._load_from_cache(cache_key)
        
        if cached_response:
            self.usage_stats["cache_hits"] += 1  # Increment cache hits counter
            return cached_response
        
        self.usage_stats["cache_misses"] += 1
        
        # Apply Anthropic's native caching mechanism
        # For system prompt, we can safely cache it as it doesn't change between requests
        if 'system' in kwargs and kwargs['system']:
            # Create a system content list with cache_control
            system_content = [{"type": "text", "text": kwargs['system'], "cache_control": {"type": "ephemeral"}}]
            
            # The Anthropic API expects a string for system, not a list of content blocks
            # So we'll use a different approach - add it as the first user message with cache_control
            if 'messages' in kwargs and kwargs['messages'] and len(kwargs['messages']) > 0:
                # Look for the first user message to add cache_control
                for i, msg in enumerate(kwargs['messages']):
                    if isinstance(msg, dict) and msg.get('role') == 'user' and 'content' in msg:
                        if isinstance(msg['content'], list) and len(msg['content']) > 0:
                            # Add cache_control to the first content block of the first user message
                            first_content = msg['content'][0]
                            if isinstance(first_content, dict):
                                first_content["cache_control"] = {"type": "ephemeral"}
                            break
        
        # Make the API call with the modified kwargs
        response = self.client.messages.create(**kwargs)
        
        # Update token usage stats
        if hasattr(response, "usage"):
            if hasattr(response.usage, "input_tokens"):
                self.usage_stats["input_tokens"] += response.usage.input_tokens
            if hasattr(response.usage, "output_tokens"):
                self.usage_stats["output_tokens"] += response.usage.output_tokens
            if hasattr(response.usage, "cache_read_input_tokens"):
                self.usage_stats["cache_read_tokens"] += response.usage.cache_read_input_tokens
            if hasattr(response.usage, "cache_creation_input_tokens") and response.usage.cache_creation_input_tokens > 0:
                self.usage_stats["cache_creation_tokens"] += response.usage.cache_creation_input_tokens
                print(f"Cache created with {response.usage.cache_creation_input_tokens} tokens")
            if hasattr(response.usage, "cache_read_input_tokens") and response.usage.cache_read_input_tokens > 0:
                print(f"Cache hit with {response.usage.cache_read_input_tokens} tokens")
        
        # Save to cache if not already cached
        self._save_to_cache(cache_key, response)
            
        return response
    
    def get_usage_stats(self):
        """Get the current usage statistics."""
        return self.usage_stats
    
    def reset_usage_stats(self):
        """Reset the usage statistics."""
        self.usage_stats = {
            "cache_hits": 0,
            "cache_misses": 0,
            "cache_writes": 0,
            "total_requests": 0,
            "cache_read_tokens": 0,
            "cache_creation_tokens": 0,
            "input_tokens": 0,
            "output_tokens": 0
        }


# Initialize cached client
cached_anthropic_client = CachedAnthropic(client=anthropic_client)


def get_client():
    """Return the initialized Anthropic client."""
    return anthropic_client


def get_cached_client():
    """Return the cached Anthropic client."""
    return cached_anthropic_client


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
        max_tokens = 8192
    
    # Log the max tokens value (only on first calculation)
    logger.info(f"Using max_tokens: {max_tokens} for model: {model_name}")
    
    # Cache the result
    _max_tokens_cache[model_name] = max_tokens
    
    return max_tokens


def reset_cache_stats():
    """
    Reset the cache and token usage statistics. This should be called when starting a new session.
    """
    cached_client = get_cached_client()
    if cached_client:
        logger.info("Resetting cache and token usage statistics")
        cached_client.reset_usage_stats()
        return True
    return False

import json
import traceback
import time
import logging
import os
from time import sleep
from threading import Thread
from agents.base_agent.watchdog import AgentWatchdog
from agents import AGENT_CONFIG
from agents.base_agent.tool_caller import ToolCaller
from agents.providers.llm import get_cached_client, get_model_name, get_max_tokens
from agents import WATCHDOG_CONFIG
from agents.base_agent.pruner import prune_messages

# Import model selector and config if available, otherwise use a fallback
try:
    from agents.providers.model_selector import use_default_model, use_advanced_model, reset_model_selection
    from agents.base_agent.model_config import TASK_TYPES
    model_config_available = True
except ImportError:
    # Fallback if model_selector is not available
    def use_default_model(): pass
    def use_advanced_model(): pass
    def reset_model_selection(): pass
    TASK_TYPES = {}
    model_config_available = False

# Configure logging for the agent - optimized for performance
logs_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'logs')
os.makedirs(logs_dir, exist_ok=True)

# Only configure logging if it hasn't been configured already
if not logging.getLogger('base_agent').handlers:
    # Use INFO level instead of DEBUG to reduce log volume
    file_handler = logging.FileHandler(os.path.join(logs_dir, 'agent.log'))
    file_handler.setLevel(logging.INFO)
    
    # Simpler log format for better performance
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(formatter)
    
    # Console handler with higher threshold to reduce console output
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.WARNING)
    console_handler.setFormatter(formatter)
    
    # Configure logger
    logger = logging.getLogger('base_agent')
    logger.setLevel(logging.INFO)
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    logger.propagate = False  # Prevent duplicate logging
else:
    logger = logging.getLogger('base_agent')

# Progress tracking
progress = {
    "status": "idle",
    "iteration": 0,
    "max_iterations": AGENT_CONFIG["max_iterations"],
    "output": "",
    "completed": False
}

class CoderAgent:
    """
    Agent responsible for building React applications based on user input.
    Uses Anthropic's Claude model for code generation and reasoning with prompt caching.
    """
    
    def __init__(self, anthropic_client, model_name, system_prompt, tools, available_functions, log_file):
        """Initialize the coder agent with necessary components."""
        self.anthropic_client = anthropic_client
        # Get the cached client for improved performance
        self.cached_client = get_cached_client()
        self.model_name = model_name
        self.current_model = model_name
        self.system_prompt = system_prompt
        self.tools = tools
        self.available_functions = available_functions
        self.log_file = log_file
        self.progress = progress
        # Track whether we should use caching
        self.use_caching = True
        
        # Initialize the tool caller for handling tool calls with the appropriate model
        self.tool_caller = ToolCaller(tools, available_functions)
        
        # Initialize the watchdog
        self.watchdog = AgentWatchdog(
            progress_dict=self.progress,
            max_inactivity_time=WATCHDOG_CONFIG["max_inactivity_time"],
            check_interval=WATCHDOG_CONFIG["check_interval"]
        )
                
    def log_to_file(self, history_dict):
        """Log the conversation history to a file."""
        try:
            with open(self.log_file, 'w') as log_file:
                json.dump(history_dict, log_file, indent=4)
        except Exception as e:
            pass  # Silent fail
    
    def start_async(self, user_input):
        """Start the agent in a separate thread."""
        self.progress["status"] = "running"
        self.progress["iteration"] = 0
        self.progress["output"] = ""
        self.progress["completed"] = False
        
        # Start the watchdog to monitor agent progress
        self.watchdog.start()
        
        thread = Thread(target=self.run, args=(user_input,))
        thread.start()
        return self.progress
    
    def estimate_token_count(self, messages):
        """Estimate the token count for a list of messages.
        
        This is a fast approximation based on character count:
        - Each character is approximately 0.25 tokens
        - Each message has a small overhead
        
        Args:
            messages (list): The list of messages to analyze
            
        Returns:
            int: Estimated token count
        """
        if not messages:
            return 0
            
        # Constants for estimation
        message_overhead = 4  # Tokens per message for metadata
        char_to_token_ratio = 0.5  # Approximate ratio for English text
        
        # Calculate total character count
        total_chars = 0
        message_count = len(messages)
        
        # Process each message with minimal overhead
        for msg in messages:
            # Skip messages without content
            if "content" not in msg:
                continue
                
            content = msg["content"]
            
            # Fast path for string content
            if isinstance(content, str):
                total_chars += len(content)
                continue
                
            # Fast path for list content
            if not isinstance(content, list):
                continue
                
            # Process content blocks efficiently
            for block in content:
                # Handle dictionary blocks (JSON format)
                if isinstance(block, dict):
                    block_type = block.get("type")
                    
                    # Text blocks - most common case
                    if block_type == "text" and "text" in block:
                        total_chars += len(block["text"])
                    # Tool use blocks
                    elif block_type == "tool_use" and "input" in block:
                        # Avoid expensive str() conversion when possible
                        input_val = block["input"]
                        if isinstance(input_val, str):
                            total_chars += len(input_val)
                        else:
                            # For non-string inputs, use a faster approximation
                            total_chars += len(repr(input_val))
                
                # Handle Anthropic API objects
                elif hasattr(block, "type"):
                    if block.type == "text" and hasattr(block, "text"):
                        total_chars += len(block.text)
                    elif block.type == "tool_use" and hasattr(block, "input"):
                        # Use faster approximation for complex objects
                        input_val = block.input
                        if isinstance(input_val, str):
                            total_chars += len(input_val)
                        else:
                            total_chars += len(repr(input_val))
        
        # Calculate final token estimate
        # Use integer division for speed
        char_tokens = int(total_chars * char_to_token_ratio)
        message_tokens = message_count * message_overhead
        
        return char_tokens + message_tokens
    
    def get_current_task_type(self, messages):
        """Extract the current task type from the messages.
        
        Args:
            messages (list): The list of messages to analyze
            
        Returns:
            str: The determined task type
        """
        # Fast path: empty messages list
        if not messages:
            return "general"
            
        # Fast path: find the last user message efficiently
        last_message_content = ""
        
        # Use a single reverse loop to find the last user message with content
        for msg in reversed(messages):
            if msg.get("role") != "user" or "content" not in msg:
                continue
                
            content = msg["content"]
            
            # Handle string content (legacy format)
            if isinstance(content, str):
                last_message_content = content
                break
                
            # Handle list content (current format)
            if not isinstance(content, list) or not content:
                continue
                
            # Find the first text block
            for block in content:
                # Handle dict blocks
                if isinstance(block, dict) and block.get("type") == "text":
                    text = block.get("text", "")
                    if text:
                        last_message_content = text
                        break
                # Handle API object blocks
                elif hasattr(block, "type") and block.type == "text" and hasattr(block, "text"):
                    if block.text:
                        last_message_content = block.text
                        break
                        
            # If we found content, stop searching
            if last_message_content:
                break
        
        # Only log a truncated version to reduce logging overhead
        if last_message_content:
            logger.info(f"Task type analysis: {last_message_content[:50]}...")
        
        # Determine task type and model in one step
        current_task_type = self.determine_task_type(last_message_content)
        model_for_task = get_model_name(task_type=current_task_type)
        
        # Update model and return task type
        self.current_model = model_for_task
        
        # Reduce logging verbosity
        logger.info(f"Using task type: {current_task_type}, model: {model_for_task}")
        return current_task_type
        
    def determine_task_type(self, content):
        """Determine the appropriate task type based on content.
        
        Args:
            content (str): The content to analyze (user input or assistant response)
            
        Returns:
            str: The determined task type
        """
        # Fast path for empty content
        if not content:
            return "code_generation"  # Default task type
            
        # Convert to lowercase once for all comparisons
        content_lower = content.lower()
        
        # Use model config if available (preferred path)
        if model_config_available and TASK_TYPES:
            # Use a more efficient approach to find matching task types
            best_match = None
            best_match_count = 0
            
            # Single pass through task types
            for type_name, type_config in TASK_TYPES.items():
                if "keywords" not in type_config:
                    continue
                    
                # Count matches efficiently
                match_count = 0
                for keyword in type_config["keywords"]:
                    if keyword in content_lower:  # Simple string contains check is fast
                        match_count += 1
                        
                # Update best match if this one has more matches
                if match_count > best_match_count:
                    best_match = type_name
                    best_match_count = match_count
            
            # Return best match if found, otherwise default
            if best_match:
                return best_match
        else:
            # Fallback with optimized checks
            # Check for debugging keywords first (most common case)
            debug_keywords = {"debug", "fix", "error", "bug", "issue", "problem"}
            for keyword in debug_keywords:
                if keyword in content_lower:
                    return "debugging"
            
            # Check for planning keywords next
            planning_keywords = {"plan", "design", "architecture", "structure"}
            for keyword in planning_keywords:
                if keyword in content_lower:
                    return "planning"
        
        # Default to code generation if no matches
        return "code_generation"
    
    def run(self, user_input):
        """Run the main agent loop."""
        # Initialize history with minimal structure for better performance
        history_dict = {"iterations": []}
        
        # Fast path for task type determination
        task_type = self.determine_task_type(user_input.lower())
        model_name = get_model_name(task_type=task_type)
        self.current_model = model_name
        self.current_task_type = task_type
            
        # Reduce logging to essential information only
        logger.info(f"Starting agent with task type: {task_type}, model: {model_name}")
        
        # Initialize key variables efficiently
        max_iterations = self.progress["max_iterations"]
        iteration = 0
        output = ""
        last_iteration_start_time = time.time()
        stall_timeout = AGENT_CONFIG["stall_timeout"]

        # Initialize messages with minimal JSON serialization
        # Avoid expensive json.dumps for history in initial message
        messages = [
            {"role": "user", "content": [{"type": "text", "text": user_input}]},
            {"role": "assistant", "content": [{"type": "text", "text": "I'll help you with your request."}]}
        ]
        
        while iteration < max_iterations:
            # Check for stalled iteration
            current_time = time.time()
            if current_time - last_iteration_start_time > stall_timeout:
                recovery_message = f"\n<h2>Step {iteration + 1} Recovery:</h2>\n"
                recovery_message += "<strong>Watchdog Alert:</strong>\n<p>Detected a stalled iteration. Attempting to recover...</p>\n"
                output += recovery_message
                self.progress["output"] = output
                # Log the stall event
                current_iteration['errors'].append({
                    'action': 'iteration_stall',
                    'error': f'Iteration stalled for more than {stall_timeout} seconds',
                    'recovery': 'Attempting automatic recovery'
                })
                # Force move to next iteration
                iteration += 1
                self.log_to_file(history_dict)
                last_iteration_start_time = current_time
                continue
            
            # Reset the iteration start time
            last_iteration_start_time = current_time
            
            self.progress["iteration"] = iteration + 1
            # Create a new iteration dictionary for each loop
            current_iteration = {
                "iteration": iteration + 1,  # Start from 1
                "actions": [],
                "llm_responses": [],
                "tool_results": [],
                "errors": []
            }
            history_dict['iterations'].append(current_iteration)

            try:
                # Call Anthropic API directly with detailed logging
                logger.info(f"Calling Anthropic API for step {iteration + 1}")
                api_call_start_time = time.time()
                max_retries = 3
                retry_count = 0
                backoff_time = 2  # Start with 2 seconds
                
                while retry_count < max_retries:
                    try:
                        # Sanitize messages to ensure no empty text blocks
                        sanitized_messages = []
                        for msg in messages:
                            if msg['role'] == 'assistant' and 'content' in msg:
                                # Filter out empty text blocks
                                filtered_content = []
                                for block in msg['content']:
                                    # Handle different types of blocks based on their structure
                                    if isinstance(block, dict):
                                        # Dictionary-style blocks (from our code)
                                        if block.get('type') == 'text':
                                            if block.get('text', '').strip():
                                                filtered_content.append(block)
                                        else:
                                            filtered_content.append(block)
                                    elif hasattr(block, 'type'):
                                        # Object-style blocks (from Anthropic API)
                                        if block.type == 'text':
                                            if block.text.strip():
                                                filtered_content.append({"type": "text", "text": block.text})
                                        elif block.type == 'tool_use':
                                            # Convert tool_use block to dictionary
                                            tool_block = {
                                                "type": "tool_use",
                                                "id": block.id if hasattr(block, 'id') else f"tool_{len(filtered_content)}",
                                                "name": block.name,
                                                "input": block.input
                                            }
                                            filtered_content.append(tool_block)
                                    else:
                                        # Unknown block type, log and skip
                                        logger.warning(f"Unknown block type: {type(block)}, skipping")
                                
                                # If we filtered out all text blocks but have tool calls, add a placeholder
                                has_text = False
                                has_tool_use = False
                                
                                for block in filtered_content:
                                    if isinstance(block, dict):
                                        if block.get('type') == 'text':
                                            has_text = True
                                        elif block.get('type') == 'tool_use':
                                            has_tool_use = True
                                    elif hasattr(block, 'type'):
                                        if block.type == 'text':
                                            has_text = True
                                        elif block.type == 'tool_use':
                                            has_tool_use = True
                                            
                                # Add a placeholder text for tool calls without text for the AI, but don't show in progress output
                                if not has_text and has_tool_use:
                                    # This text is only for the AI's context, not for the progress output
                                    filtered_content.insert(0, {"type": "text", "text": "Using tool..."})
                                    # Flag this message to not be included in progress output
                                    self.progress["skip_tool_placeholder"] = True  
                                
                                # Only add the message if it has content
                                if filtered_content:
                                    sanitized_msg = msg.copy()
                                    sanitized_msg['content'] = filtered_content
                                    sanitized_messages.append(sanitized_msg)
                                else:
                                    logger.warning(f"Skipping empty assistant message at position {len(sanitized_messages)}")
                            else:
                                sanitized_messages.append(msg)
                        
                        # Use the appropriate client based on caching preference
                        if self.use_caching:
                            # Get the current task type based on the latest messages
                            current_task_type = self.get_current_task_type(sanitized_messages)
                            
                            # Get the model name for this task type
                            model_name = get_model_name(task_type=current_task_type)
                            
                            # Update the current model attribute
                            self.current_model = model_name
                            
                            # Log detailed information about the model selection
                            logger.info(f"Main API call - Task type: {current_task_type}, using model: {model_name}")
                            
                            # Get the appropriate max tokens for the model
                            max_tokens_value = get_max_tokens(model_name)
                            
                            # Check if we're approaching token limits and prune if necessary
                            # Reserve 20% of the max tokens for the response
                            max_input_tokens = int(max_tokens_value * 0.7)
                            estimated_tokens = self.estimate_token_count(sanitized_messages)
                            
                            if estimated_tokens > max_input_tokens:
                                logger.warning(f"Token count ({estimated_tokens}) approaching limit ({max_tokens_value}). Pruning messages...")
                                sanitized_messages = prune_messages(sanitized_messages, max_input_tokens)
                                # Log the pruned message count
                                logger.info(f"After pruning: {len(sanitized_messages)} messages with approximately {self.estimate_token_count(sanitized_messages)} tokens")
                                # Update the original messages with the pruned version
                                messages = sanitized_messages.copy()
                            
                            # Use the cached client with prompt caching enabled
                            # For system prompt and tools, we can safely cache them as they don't change between requests
                            response = self.cached_client.messages(
                                messages=sanitized_messages,
                                model=model_name,  # Use the model selector
                                system=self.system_prompt,
                                tools=self.tools,
                                max_tokens=max_tokens_value,  # Use model-specific max tokens
                                temperature=0.7,
                                use_cache=True,
                                tool_choice={"type": "auto"}
                            )
                            
                            # Log the model and max tokens used
                            logger.info(f"Using model: {model_name} with max_tokens: {max_tokens_value}")
                            
                            # Log detailed cache and token usage statistics
                            cache_stats = self.cached_client.get_usage_stats()
                            logger.info(f"Cache stats: hits={cache_stats['cache_hits']}, misses={cache_stats['cache_misses']}, writes={cache_stats['cache_writes']}")
                            
                            # Log token usage information
                            if hasattr(response, 'usage'):
                                usage = response.usage
                                logger.info(f"Token usage - Input: {getattr(usage, 'input_tokens', 'N/A')}, Output: {getattr(usage, 'output_tokens', 'N/A')}")
                                
                                # Log cache-specific token information if available
                                if hasattr(usage, 'cache_read_input_tokens') and usage.cache_read_input_tokens > 0:
                                    logger.info(f"Cache hit detected - Read tokens: {usage.cache_read_input_tokens}")
                                if hasattr(usage, 'cache_creation_input_tokens') and usage.cache_creation_input_tokens > 0:
                                    logger.info(f"Cache creation - Creation tokens: {usage.cache_creation_input_tokens}")
                                    
                                # Calculate and log running totals
                                current_total = getattr(usage, 'input_tokens', 0) + getattr(usage, 'output_tokens', 0)
                                logger.info(f"Current request total tokens: {current_total}")
                                logger.info(f"Running total tokens: {cache_stats['input_tokens'] + cache_stats['output_tokens']}")
                                
                                # Estimate cost (approximate, based on Claude pricing)
                                # Get model-specific pricing
                                try:
                                    from agents.base_agent.model_config import get_model_pricing
                                    pricing = get_model_pricing(self.current_model)
                                except ImportError:
                                    # Fallback to default pricing if import fails
                                    pricing = {
                                        "base_input": 0.0008,  # $0.80 per million tokens
                                        "cache_writes": 0.001,  # $1 per million tokens
                                        "cache_hits": 0.00008, # $0.08 per million tokens
                                        "output": 0.004       # $4 per million tokens
                                    }
                                    
                                # Calculate costs for current request
                                base_input_tokens = getattr(usage, 'input_tokens', 0)
                                cache_write_tokens = getattr(usage, 'cache_creation_input_tokens', 0)
                                cache_hit_tokens = getattr(usage, 'cache_read_input_tokens', 0)
                                output_tokens = getattr(usage, 'output_tokens', 0)
                                
                                # If we have cache tokens, adjust base input tokens
                                if cache_write_tokens > 0 or cache_hit_tokens > 0:
                                    # Base input tokens are those not from cache hits or writes
                                    base_input_tokens = max(0, base_input_tokens - cache_write_tokens - cache_hit_tokens)
                                
                                # Calculate costs for each category
                                base_input_cost = (base_input_tokens / 1000) * pricing["base_input"]
                                cache_write_cost = (cache_write_tokens / 1000) * pricing["cache_writes"]
                                cache_hit_cost = (cache_hit_tokens / 1000) * pricing["cache_hits"]
                                output_cost = (output_tokens / 1000) * pricing["output"]
                                
                                # Calculate total cost for current request
                                current_request_cost = base_input_cost + cache_write_cost + cache_hit_cost + output_cost
                                
                                logger.info(f"Model: {self.current_model}")
                                logger.info(f"Current request estimated cost: ${current_request_cost:.4f}")
                                
                                # Calculate running total cost from cache stats
                                # Get total tokens from cache stats
                                total_base_input = cache_stats.get('input_tokens', 0) - cache_stats.get('cache_creation_tokens', 0) - cache_stats.get('cache_read_tokens', 0)
                                total_base_input = max(0, total_base_input)  # Ensure it's not negative
                                
                                # Calculate total cost from cache stats
                                total_cost = (total_base_input / 1000) * pricing["base_input"] + \
                                             (cache_stats.get('cache_creation_tokens', 0) / 1000) * pricing["cache_writes"] + \
                                             (cache_stats.get('cache_read_tokens', 0) / 1000) * pricing["cache_hits"] + \
                                             (cache_stats.get('output_tokens', 0) / 1000) * pricing["output"]
                                
                                logger.info(f"Running total estimated cost: ${total_cost:.4f}")
                                
                                # Add token usage to the current iteration for history tracking
                                current_iteration['token_usage'] = {
                                    'input_tokens': getattr(usage, 'input_tokens', 0),
                                    'output_tokens': getattr(usage, 'output_tokens', 0),
                                    'total_tokens': current_total,
                                    'estimated_cost': current_request_cost
                                }
                        else:
                            # Fall back to the regular client if caching is disabled
                            # Get the current task type based on the latest messages
                            current_task_type = self.get_current_task_type(sanitized_messages)
                            
                            # Get the model name for this task type
                            model_name = get_model_name(task_type=current_task_type)
                            
                            # Log detailed information about the model selection
                            logger.info(f"Non-cached API call - Task type: {current_task_type}, using model: {model_name}")
                            
                            # Get the appropriate max tokens for the model
                            max_tokens_value = get_max_tokens(model_name)
                            
                            # Check if we're approaching token limits and prune if necessary
                            # Reserve 20% of the max tokens for the response
                            max_input_tokens = int(max_tokens_value * 0.7)
                            estimated_tokens = self.estimate_token_count(sanitized_messages)
                            
                            if estimated_tokens > max_input_tokens:
                                logger.warning(f"Token count ({estimated_tokens}) approaching limit ({max_tokens_value}). Pruning messages...")
                                sanitized_messages = prune_messages(sanitized_messages, max_input_tokens)
                                # Log the pruned message count
                                logger.info(f"After pruning: {len(sanitized_messages)} messages with approximately {self.estimate_token_count(sanitized_messages)} tokens")
                                # Update the original messages with the pruned version
                                messages = sanitized_messages.copy()
                            
                            # Update the current model attribute for non-caching path
                            self.current_model = model_name
                            
                            # Use the regular client without caching
                            response = self.anthropic_client.messages.create(
                                messages=sanitized_messages,
                                model=model_name,  # Use the model selector
                                system=self.system_prompt,
                                tools=self.tools,
                                max_tokens=4096,  # Use model-specific max tokens
                                temperature=0.7,
                                tool_choice={"type": "auto"}
                            )
                            
                            # Log the model and max tokens used
                            logger.info(f"Using model: {model_name} with max_tokens: {max_tokens_value}")
                        api_call_duration = time.time() - api_call_start_time
                        logger.info(f"Anthropic API call completed in {api_call_duration:.2f} seconds")
                        
                        # Log detailed response metadata
                        if hasattr(response, 'id'):
                            logger.debug(f"Response ID: {response.id}")
                        
                        # Enhanced token usage logging
                        if hasattr(response, 'usage'):
                            usage = response.usage
                            logger.info("===== CURRENT REQUEST TOKEN USAGE =====")
                            logger.info(f"Input Tokens: {getattr(usage, 'input_tokens', 'N/A')}")
                            logger.info(f"Output Tokens: {getattr(usage, 'output_tokens', 'N/A')}")
                            
                            # Calculate totals
                            current_total = getattr(usage, 'input_tokens', 0) + getattr(usage, 'output_tokens', 0)
                            logger.info(f"Total Tokens: {current_total}")
                            
                            # Log cache-specific token information if available
                            if hasattr(usage, 'cache_read_input_tokens') and usage.cache_read_input_tokens > 0:
                                logger.info(f"Cache Read Tokens: {usage.cache_read_input_tokens}")
                            if hasattr(usage, 'cache_creation_input_tokens') and usage.cache_creation_input_tokens > 0:
                                logger.info(f"Cache Creation Tokens: {usage.cache_creation_input_tokens}")
                            
                            # Get model-specific pricing
                            try:
                                from agents.base_agent.model_config import get_model_pricing
                                pricing = get_model_pricing(self.current_model)
                            except ImportError:
                                # Fallback to default pricing if import fails
                                pricing = {
                                    "base_input": 0.0008,  # $0.80 per million tokens
                                    "cache_writes": 0.001,  # $1 per million tokens
                                    "cache_hits": 0.00008, # $0.08 per million tokens
                                    "output": 0.004       # $4 per million tokens
                                }
                                
                            # Calculate costs for different token types
                            base_input_tokens = getattr(usage, 'input_tokens', 0)
                            cache_write_tokens = getattr(usage, 'cache_creation_input_tokens', 0)
                            cache_hit_tokens = getattr(usage, 'cache_read_input_tokens', 0)
                            output_tokens = getattr(usage, 'output_tokens', 0)
                            
                            # If we have cache tokens, adjust base input tokens
                            if cache_write_tokens > 0 or cache_hit_tokens > 0:
                                # Base input tokens are those not from cache hits or writes
                                base_input_tokens = max(0, base_input_tokens - cache_write_tokens - cache_hit_tokens)
                            
                            # Calculate costs for each category
                            base_input_cost = (base_input_tokens / 1000) * pricing["base_input"]
                            cache_write_cost = (cache_write_tokens / 1000) * pricing["cache_writes"]
                            cache_hit_cost = (cache_hit_tokens / 1000) * pricing["cache_hits"]
                            output_cost = (output_tokens / 1000) * pricing["output"]
                            
                            # Calculate total cost
                            total_cost = base_input_cost + cache_write_cost + cache_hit_cost + output_cost
                            
                            # Log detailed cost breakdown
                            logger.info(f"Model: {self.current_model}")
                            logger.info(f"Base Input Cost: ${base_input_cost:.4f} ({base_input_tokens} tokens)")
                            if cache_write_tokens > 0:
                                logger.info(f"Cache Write Cost: ${cache_write_cost:.4f} ({cache_write_tokens} tokens)")
                            if cache_hit_tokens > 0:
                                logger.info(f"Cache Hit Cost: ${cache_hit_cost:.4f} ({cache_hit_tokens} tokens)")
                            logger.info(f"Output Cost: ${output_cost:.4f} ({output_tokens} tokens)")
                            logger.info(f"Total Estimated Cost: ${total_cost:.4f}")
                            logger.info("=====================================")
                            
                            # Add token usage to the current iteration for history tracking
                            current_iteration['token_usage'] = {
                                'input_tokens': getattr(usage, 'input_tokens', 0),
                                'output_tokens': getattr(usage, 'output_tokens', 0),
                                'total_tokens': current_total,
                                'estimated_cost': total_cost,
                                'cache_read_tokens': getattr(usage, 'cache_read_input_tokens', 0),
                                'cache_creation_tokens': getattr(usage, 'cache_creation_input_tokens', 0)
                            }
                            
                        # Success, break out of retry loop
                        break
                        
                    except Exception as api_error:
                        api_call_duration = time.time() - api_call_start_time
                        retry_count += 1
                        
                        # Check if we should retry
                        if retry_count < max_retries:
                            logger.warning(f"Anthropic API call failed (attempt {retry_count}/{max_retries}): {str(api_error)}. Retrying in {backoff_time}s...")
                            sleep(backoff_time)
                            backoff_time *= 2  # Exponential backoff
                        else:
                            logger.error(f"Anthropic API call failed after {api_call_duration:.2f} seconds and {max_retries} attempts: {str(api_error)}")
                            # Re-raise to be caught by the outer try-except
                            raise

                # Anthropic's response structure is different from LiteLLM
                if not response.content:
                    error = "No content in response"
                    current_iteration['errors'].append({'action': 'llm_completion', 'error': error})
                    
                    # Add a placeholder response to avoid hanging
                    # output += f"\n<h2>Step {iteration + 1}:</h2>\n"
                    output += "<strong>Brain:</strong>\n<p>Empty response received. Continuing from last step.</p>\n"
                    
                    self.progress["output"] = output
                    self.log_to_file(history_dict)
                    sleep(5)
                    iteration += 1
                    continue
                
                # Extract LLM response and append to current iteration
                # Anthropic returns content as a list of blocks
                response_message = response
                content = ""
                has_valid_content = False
                
                for block in response.content:
                    if block.type == "text":
                        text_content = block.text
                        if text_content.strip():  # Check if there's actual content after trimming
                            has_valid_content = True
                        content += text_content
                
                # If no valid content was found, log this issue
                if not has_valid_content:
                    logger.warning("Response contained no valid text content, only tool calls")
                    # Add a placeholder to ensure we have something to display
                    content = "[Processing tool calls...]\n"
                
                # Trim any trailing whitespace to avoid API errors
                content = content.rstrip()
                current_iteration['llm_responses'].append(content)

                # Prepare the output string
                # output += f"\n<h2>Step {iteration + 1}:</h2>\n"
                
                # Get tool calls from Anthropic response
                tool_calls = []
                for block in response.content:
                    if block.type == "tool_use":
                        tool_calls.append(block)

                if tool_calls:
                    # Use the ToolCaller with the appropriate model based on both task type and tool
                    first_tool_name = tool_calls[0].name if tool_calls else None
                    
                    # Determine the current task type based on the conversation context
                    current_task_type = self.get_current_task_type(sanitized_messages)
                    
                    # For code generation tools, prioritize the task type over the tool mapping
                    code_generation_tools = ["create_file", "update_file", "edit_file", "generate_code"]
                    
                    if first_tool_name in code_generation_tools and current_task_type in ["code_generation", "debugging", "planning", "complex_reasoning"]:
                        # Use the task-specific model for code generation tools
                        tool_model = get_model_name(task_type=current_task_type)
                        logger.info(f"Using task-specific model for code generation tool: {first_tool_name}, task type: {current_task_type}")
                    else:
                        # For other tools, use the tool-specific model mapping
                        tool_model = get_model_name(tool_name=first_tool_name) if first_tool_name else get_model_name(task_type="tool_execution")
                        logger.info(f"Using tool-specific model for tool: {first_tool_name}")
                    
                    model_display = "SONNET" if "sonnet" in tool_model.lower() else "HAIKU"
                    logger.info(f"Selected model for tool calls in step {iteration + 1}: {tool_model}")
                    
                    use_tool_caller = True  # Flag to indicate we're using the tool caller
                    # Add all tool calls to the output
                    # output += "<strong>[Noir Agent - Tool Calls]</strong> " + content + "\n"
                    
                    # First, add the assistant message with all tool calls
                    assistant_content = []
                    
                    # Add text blocks from the response
                    has_text_block = False
                    for block in response.content:
                        if block.type == "text":
                            # Only add non-empty text blocks
                            text_content = block.text.rstrip()
                            if text_content:  # Only add if not empty
                                assistant_content.append({"type": "text", "text": text_content})
                                has_text_block = True
                        elif block.type == "tool_use":
                            # Include all tool calls
                            assistant_content.append(block)
                    
                    # If no text blocks were added, add a placeholder
                    if not has_text_block:
                        assistant_content.insert(0, {"type": "text", "text": "Using tools..."})
                    
                    # Log what we're doing for debugging
                    logger.debug(f"Adding assistant message with {len(tool_calls)} tool calls")
                    messages.append({"role": "assistant", "content": assistant_content})
                    
                    # Process all tool calls in batch
                    tool_results = []
                    
                    # If using the tool caller, add information about which model is being used
                    if use_tool_caller:
                        # output += f"<div class='tool-call'><strong>Using {model_display} for tool calls</strong></div>\n"
                        
                        # Call the ToolCaller with the appropriate model based on the tool being called
                        # Create a simplified message history for the tool caller
                        tool_messages = []
                        # Add the last few messages for context
                        context_count = min(3, len(sanitized_messages))  # Use sanitized_messages which are already JSON serializable
                        for msg in sanitized_messages[-context_count:]:
                            tool_messages.append(msg)
                            
                        # Call the ToolCaller with the specific tool name and current task type
                        # Pass the first tool name to ensure the correct model is used
                        first_tool_name = tool_calls[0].name if tool_calls else None
                        
                        # Get the current task type for this step
                        current_task_type = self.get_current_task_type(sanitized_messages)
                        
                        # Log detailed information about the tool call and model selection
                        logger.info(f"Tool call detected: {first_tool_name}")
                        logger.info(f"Current task type for tool call: {current_task_type}")
                        
                        # Create a new ToolCaller instance with the current task type and tool name
                        # This ensures we use the correct model based on both the task type and tool
                        tool_caller = ToolCaller(self.tools, self.available_functions, task_type=current_task_type, tool_name=first_tool_name)
                        
                        # Log the model being used for this tool call
                        logger.info(f"Using model for tool call {first_tool_name}: {tool_caller.model_name}")
                        
                        # Call the tool caller with the current context
                        tool_caller_result = tool_caller.call_tools(tool_messages, self.system_prompt, first_tool_name)
                        
                        # Log the result of the tool call
                        logger.info(f"Tool call {first_tool_name} completed with model: {tool_caller.model_name}")
                        
                        # Add the formatted output to the progress output
                        if "formatted_output" in tool_caller_result:
                            output += tool_caller_result["formatted_output"]
                    
                    # Process each tool call
                    for tool_call in tool_calls:
                        function_name = tool_call.name
                        function_to_call = self.available_functions.get(function_name)
                        tool_result = {"tool_use_id": tool_call.id}

                        if not function_to_call:
                            error_message = f"Tool '{function_name}' is not available."
                            current_iteration['errors'].append({
                                'action': f'tool_call_{function_name}',
                                'error': error_message,
                                'traceback': 'No traceback available.'
                            })
                            tool_result["content"] = f"Error: Tool '{function_name}' is not available."
                            tool_results.append(tool_result)
                            continue

                        try:
                            # Check if input is already a dict or needs to be parsed from JSON
                            if isinstance(tool_call.input, dict):
                                function_args = tool_call.input
                            else:
                                function_args = json.loads(tool_call.input)

                            # Check if this is a long-running tool that might cause timeouts
                            long_running_tools = ['validate_and_reload_metadata']
                            is_long_running = function_name in long_running_tools
                            
                            if is_long_running:
                                logger.info(f"Executing long-running tool: {function_name}")
                                # Set a longer timeout for long-running tools
                                tool_start_time = time.time()
                                
                            # Call the tool function and store result
                            function_response = function_to_call(**function_args)
                            
                            if is_long_running:
                                tool_duration = time.time() - tool_start_time
                                logger.info(f"Long-running tool {function_name} completed in {tool_duration:.2f} seconds")

                            # Append the tool result under the current iteration
                            current_iteration['tool_results'].append({
                                'tool': function_name,
                                'result': function_response
                            })

                            # Include tool result in the output, except for fetch_code
                            if function_name != "fetch_code":
                                output += f"<strong>Tool Output ({function_name}):</strong>\n<pre>{function_response}</pre>\n"

                            # Ensure function_response is a string as required by Anthropic API
                            if not isinstance(function_response, str):
                                try:
                                    # Try to convert to JSON string if it's a complex object
                                    function_response_str = json.dumps(function_response)
                                    logger.debug(f"Converted complex object to JSON string for tool result: {function_name}")
                                except Exception as json_error:
                                    # If JSON conversion fails, use string representation
                                    function_response_str = str(function_response)
                                    logger.warning(f"Failed to convert tool result to JSON, using str() instead: {json_error}")
                            else:
                                function_response_str = function_response
                            
                            # Add tool result to the batch
                            tool_result["content"] = function_response_str
                            tool_results.append(tool_result)
                            logger.debug(f"Added tool result for: {function_name} (ID: {tool_call.id})")

                            # Check if the assistant called 'task_completed' to signal completion
                            if function_name == "task_completed":
                                self.progress["status"] = "completed"
                                self.progress["completed"] = True
                                output += "<h2>COMPLETE</h2>"
                                self.progress["output"] = output
                                self.log_to_file(history_dict)
                                # Stop the watchdog on early completion
                                self.watchdog.stop()
                                return output  # Exit the function

                        except Exception as tool_error:
                            error_message = f"Error executing {function_name}: {tool_error}"
                            current_iteration['errors'].append({
                                'action': f'tool_call_{function_name}',
                                'error': error_message,
                                'traceback': traceback.format_exc()
                            })
                            
                            # Add error response to the batch
                            tool_result["content"] = f"Error executing tool: {str(tool_error)}"
                            tool_results.append(tool_result)
                    
                    # Add all tool results in a single message
                    if tool_results:
                        tool_result_content = [{"type": "tool_result", **result} for result in tool_results]
                        messages.append({
                            "role": "user", 
                            "content": tool_result_content
                        })
                        logger.debug(f"Added batch of {len(tool_results)} tool results")

                    # After processing all tool calls, make a final call to get the LLM's response
                    
                # If we had tool calls, make a final call to get the LLM's response
                if tool_calls:
                    # Second response to include the tool call
                    # Second call to Anthropic API after tool execution
                    logger.info(f"Making second Anthropic API call after all tool executions in step {iteration + 1}")
                    second_api_call_start_time = time.time()
                    max_retries = 3
                    retry_count = 0
                    backoff_time = 2  # Start with 2 seconds
                    
                    while retry_count < max_retries:
                        try:
                            # Sanitize messages to ensure no empty text blocks
                            sanitized_messages = []
                            for msg in messages:
                                if msg['role'] == 'assistant' and 'content' in msg:
                                    # Filter out empty text blocks
                                    filtered_content = []
                                    for block in msg['content']:
                                        # Handle different types of blocks based on their structure
                                        if isinstance(block, dict):
                                            # Dictionary-style blocks (from our code)
                                            if block.get('type') == 'text':
                                                if block.get('text', '').strip():
                                                    filtered_content.append(block)
                                            else:
                                                filtered_content.append(block)
                                        elif hasattr(block, 'type'):
                                            # Object-style blocks (from Anthropic API)
                                            if block.type == 'text':
                                                if block.text.strip():
                                                    filtered_content.append({"type": "text", "text": block.text})
                                            elif block.type == 'tool_use':
                                                # Convert tool_use block to dictionary
                                                tool_block = {
                                                    "type": "tool_use",
                                                    "id": block.id if hasattr(block, 'id') else f"tool_{len(filtered_content)}",
                                                    "name": block.name,
                                                    "input": block.input
                                                }
                                                filtered_content.append(tool_block)
                                        else:
                                            # Unknown block type, log and skip
                                            logger.warning(f"Unknown block type: {type(block)}, skipping")
                                    
                                    # If we filtered out all text blocks but have tool calls, add a placeholder
                                    has_text = False
                                    has_tool_use = False
                                    
                                    for block in filtered_content:
                                        if isinstance(block, dict):
                                            if block.get('type') == 'text':
                                                has_text = True
                                            elif block.get('type') == 'tool_use':
                                                has_tool_use = True
                                        elif hasattr(block, 'type'):
                                            if block.type == 'text':
                                                has_text = True
                                            elif block.type == 'tool_use':
                                                has_tool_use = True
                                                
                                    if not has_text and has_tool_use:
                                        filtered_content.insert(0, {"type": "text", "text": "Using tool..."})
                                    
                                    # Only add the message if it has content
                                    if filtered_content:
                                        sanitized_msg = msg.copy()
                                        sanitized_msg['content'] = filtered_content
                                        sanitized_messages.append(sanitized_msg)
                                    else:
                                        logger.warning(f"Skipping empty assistant message at position {len(sanitized_messages)}")
                                else:
                                    sanitized_messages.append(msg)
                            
                            # Get the current task type for this step
                            current_task_type = self.get_current_task_type(sanitized_messages)
                            
                            # Get the appropriate model for this task type
                            task_specific_model = get_model_name(task_type=current_task_type)
                            
                            # Log which model we're using for the second API call
                            logger.info(f"Second API call - Task type: {current_task_type}, using model: {task_specific_model}")
                            
                            second_response = self.anthropic_client.messages.create(
                                model=task_specific_model,
                                system=self.system_prompt,
                                messages=sanitized_messages,
                                max_tokens=4096
                            )
                            second_api_call_duration = time.time() - second_api_call_start_time
                            logger.info(f"Second Anthropic API call completed in {second_api_call_duration:.2f} seconds")
                            
                            # Log response metadata
                            if hasattr(second_response, 'id'):
                                logger.debug(f"Second response ID: {second_response.id}")
                            if hasattr(second_response, 'usage'):
                                logger.debug(f"Second token usage: {second_response.usage}")
                                
                            # Success, break out of retry loop
                            break
                            
                        except Exception as second_api_error:
                            second_api_call_duration = time.time() - second_api_call_start_time
                            retry_count += 1
                            
                            # Check if we should retry
                            if retry_count < max_retries:
                                logger.warning(f"Second Anthropic API call failed (attempt {retry_count}/{max_retries}): {str(second_api_error)}. Retrying in {backoff_time}s...")
                                sleep(backoff_time)
                                backoff_time *= 2  # Exponential backoff
                            else:
                                logger.error(f"Second Anthropic API call failed after {second_api_call_duration:.2f} seconds and {max_retries} attempts: {str(second_api_error)}")
                                # Add error to iteration history
                                current_iteration['errors'].append({
                                    'action': 'second_llm_completion',
                                    'error': str(second_api_error),
                                    'traceback': traceback.format_exc()
                                })
                                # Continue with empty response
                                second_response = None
                    if second_response and second_response.content:
                        second_response_message = second_response
                        content = ""
                        has_valid_content = False
                        
                        for block in second_response.content:
                            if block.type == "text":
                                text_content = block.text
                                if text_content.strip():  # Check if there's actual content after trimming
                                    has_valid_content = True
                                content += text_content
                        
                        # If no valid content was found, add a placeholder
                        if not has_valid_content:
                            logger.warning("Second response contained no valid text content")
                            content = "[Continuing to next step...]\n"
                            
                        # Trim any trailing whitespace to avoid API errors
                        content = content.rstrip()
                        current_iteration['llm_responses'].append(content)
                        # Get the model name from the current model being used
                        model_name = get_model_name()
                        # Extract a readable model name (HAIKU/SONNET)
                        if "haiku" in model_name.lower():
                            model_display_name = "HAIKU"
                        elif "sonnet" in model_name.lower():
                            model_display_name = "SONNET"
                        else:
                            model_display_name = model_name.upper()
                        output += f"<strong>Brain:</strong>\n<p>{content}</p>\n"
                        # For Anthropic, we need to format the message correctly
                        # Create a modified version of the content without trailing whitespace
                        modified_content = []
                        has_text_block = False
                        
                        for block in second_response.content:
                            # Handle different types of blocks based on their structure
                            if hasattr(block, 'type'):
                                if block.type == "text":
                                    # Create a new block with trimmed text
                                    text_content = block.text.rstrip()
                                    if text_content:  # Only add non-empty text blocks
                                        modified_block = {"type": "text", "text": text_content}
                                        modified_content.append(modified_block)
                                        has_text_block = True
                                elif block.type == "tool_use":
                                    # Convert tool_use block to dictionary
                                    tool_block = {
                                        "type": "tool_use",
                                        "id": block.id if hasattr(block, 'id') else f"tool_{len(modified_content)}",
                                        "name": block.name,
                                        "input": block.input
                                    }
                                    modified_content.append(tool_block)
                            elif isinstance(block, dict):
                                # Already in dictionary format
                                if block.get('type') == 'text':
                                    if block.get('text', '').strip():
                                        modified_content.append(block)
                                        has_text_block = True
                                else:
                                    modified_content.append(block)
                            else:
                                # Unknown block type, log and skip
                                logger.warning(f"Unknown block type in second response: {type(block)}, skipping")
                        
                        # If no text blocks were added, add a placeholder
                        if not has_text_block:
                            modified_content.insert(0, {"type": "text", "text": "Response after tool execution."})
                            
                        messages.append({"role": "assistant", "content": modified_content})
                    else:
                        error = "No content in second response"
                        current_iteration['errors'].append({'action': 'second_llm_completion', 'error': error})
                        # Add a placeholder response to avoid hanging
                        output += "<strong>Brain:</strong>\n<p>Empty response received. Continuing from last step.</p>\n"
                        
                        # Simple error recovery without task optimizer
                        recovery_message = "Continuing with the next step. Please provide a response."
                        messages.append({"role": "user", "content": [{"type": "text", "text": recovery_message}]})

                else:
                    # Get the model name from the current model being used
                    model_name = get_model_name()
                    # Extract a readable model name (HAIKU/SONNET)
                    if "haiku" in model_name.lower():
                        model_display_name = "HAIKU"
                    elif "sonnet" in model_name.lower():
                        model_display_name = "SONNET"
                    else:
                        model_display_name = model_name.upper()
                    output += f"<strong>Brain:</strong>\n<p>{content}</p>\n"
                    # For Anthropic, we need to format the message correctly
                    # Create a modified version of the content without trailing whitespace
                    modified_content = []
                    for block in response.content:
                        if block.type == "text":
                            # Create a new block with trimmed text
                            modified_block = {"type": "text", "text": block.text.rstrip()}
                            modified_content.append(modified_block)
                        else:
                            # Keep non-text blocks as is
                            modified_content.append(block)
                    messages.append({"role": "assistant", "content": modified_content})

                self.progress["output"] = output

            except Exception as e:
                error = str(e)
                current_iteration['errors'].append({
                    'action': 'main_loop',
                    'error': error,
                    'traceback': traceback.format_exc()
                })

            iteration += 1
            self.log_to_file(history_dict)
            sleep(AGENT_CONFIG["sleep_time"])

        if iteration >= max_iterations:
            self.progress["status"] = "completed"

        self.progress["completed"] = True
        self.progress["status"] = "completed"
        
        # Stop the watchdog when the agent completes its task
        self.watchdog.stop()
        
        # Reset model selection to ensure a clean state for the next task
        reset_model_selection()

        return output

# Provide access to the progress dictionary
def get_progress():
    """Return the current progress of the agent."""
    return progress

import json
import time
import logging
import os
from typing import Dict, List, Any, Optional, Set
from anthropic import Anthropic
from anthropic.types import ContentBlock, Message, MessageParam, ToolUseBlock

from agents.providers.llm import get_cached_client, get_model_name, get_max_tokens

# Configure logging
logger = logging.getLogger('base_agent')

class ToolCaller:
    """
    A specialized class for handling tool calls using Claude 3.5 Haiku model.
    This provides a more efficient and cost-effective way to handle tool calls
    while keeping the main agent conversation with a more capable model.
    """
    
    # Track which tools have been executed to prevent duplicate calls
    _executed_tools = set()
    
    # Track pruned tool IDs to handle gracefully when referenced
    _pruned_tool_ids = set()
    
    def __init__(self, tools, available_functions, task_type=None, tool_name=None):
        """Initialize the tool caller with necessary components.
        
        Args:
            tools: The available tools definition
            available_functions: The functions that can be called
            task_type: Optional task type to use for model selection
            tool_name: Optional tool name to use for model selection
        """
        # Get the cached client for improved performance
        self.cached_client = get_cached_client()
        
        # For code generation tools, prioritize the task type over the tool mapping
        code_generation_tools = []
        
        # Select the model based on the task type and tool name
        if tool_name in code_generation_tools and task_type in ["code_generation", "debugging", "planning", "complex_reasoning"]:
            # Use the task-specific model for code generation tools
            self.model_name = get_model_name(task_type=task_type)
            logger.info(f"ToolCaller using task-specific model for code generation tool: {tool_name}, task type: {task_type}")
        else:
            # For other tools, use the tool-specific model mapping
            self.model_name = get_model_name(tool_name=tool_name) if tool_name else get_model_name(task_type="tool_execution")
            logger.info(f"ToolCaller using tool-specific model for tool: {tool_name}")
            
        self.tools = tools
        self.available_functions = available_functions
        
        # Track the last tool called to prevent automatic task completion after validation
        self.last_tool_called = None
        
        # Track usage statistics
        self.stats = {
            "total_calls": 0,
            "successful_calls": 0,
            "failed_calls": 0,
            "total_tokens": 0,
            "total_time": 0
        }
    
    def call_tools(self, messages: List[Dict], system_prompt: str, tool_name: Optional[str] = None) -> Dict:
        """
        Call tools using the appropriate model based on the tool being called.
        
        Args:
            messages: The conversation history
            system_prompt: The system prompt to use
            tool_name: The name of the specific tool being called (optional)
            
        Returns:
            A dictionary containing the response and metadata
        """
        start_time = time.time()
        self.stats["total_calls"] += 1
        
        try:
            # Use the provided tool_name if available, otherwise extract it from messages
            # Make sure we validate the provided tool_name as well
            if tool_name and tool_name not in self.available_functions:
                logger.warning(f"Attempted to call undefined tool: {tool_name}. Ignoring tool call.")
                extracted_tool_name = None
            else:
                extracted_tool_name = tool_name or self._extract_tool_name(messages)
            
            # Prevent task_completed from being called automatically after validate_and_reload_metadata
            if extracted_tool_name == "task_completed" and self.last_tool_called == "validate_and_reload_metadata":
                logger.warning("Prevented automatic task_completed call after validate_and_reload_metadata")
                return {
                    "response": {
                        "content": [{
                            "type": "text", 
                            "text": "[Automatic task completion after validation is not allowed. Please review the validation results and explicitly call task_completed only if all requirements are met.]"
                        }]
                    },
                    "metadata": {
                        "model": self.model_name,
                        "elapsed_time": time.time() - start_time,
                        "tokens": 0,
                        "prevented_auto_completion": True
                    }
                }
            
            # Update the last tool called for tracking
            self.last_tool_called = extracted_tool_name
            
            # If no valid tool name was extracted, check if we're trying to reference a pruned tool ID
            if not extracted_tool_name:
                # Check if there are any references to pruned tool IDs in the most recent messages
                pruned_tool_referenced = self._check_for_pruned_tool_references(messages)
                
                if pruned_tool_referenced:
                    # Return a special response indicating that the tool call was pruned
                    logger.warning("Returning special response for pruned tool ID reference")
                    elapsed_time = time.time() - start_time
                    self.stats["total_time"] += elapsed_time
                    
                    return {
                        "response": {
                            "content": [{
                                "type": "text", 
                                "text": "[The referenced tool call was pruned from the conversation history. Please continue without it or try a new approach.]"
                            }]
                        },
                        "metadata": {
                            "model": self.model_name,
                            "elapsed_time": elapsed_time,
                            "tokens": 0,
                            "pruned_reference": True
                        }
                    }
            
            # Use the model that was set during initialization
            # This ensures we respect the task-specific model selection
            model_to_use = self.model_name
            
            # Log which model we're using and why
            logger.info(f"Using model {model_to_use} for tool call {extracted_tool_name or 'unknown'}")
            logger.info(f"Model selection was determined during ToolCaller initialization")
                
            # Log the tool call attempt
            logger.info(f"Calling tool {extracted_tool_name or 'unknown'} using {model_to_use}")
            
            # Mark the tool as being executed in the messages to prevent duplicate calls
            self._mark_tool_as_executing(messages, extracted_tool_name)
            
            # Sanitize messages to ensure they're JSON serializable
            sanitized_messages = self._sanitize_messages(messages)
            
            # Get the appropriate max tokens for the model
            max_tokens_value = get_max_tokens(model_to_use)
            
            # Make the API call with the appropriate model
            # Disable caching for tool calls to avoid cache_control limits
            response = self.cached_client.messages(
                messages=sanitized_messages,
                model=model_to_use,
                system=system_prompt,
                tools=self.tools,
                max_tokens=max_tokens_value,
                temperature=0.7,
                use_cache=False,  # Disable caching to avoid cache_control limits
                tool_choice={"type": "auto"}
            )
            
            # Log the model and max tokens used
            logger.info(f"Tool call using model: {model_to_use} with max_tokens: {max_tokens_value}")
            
            # Update statistics
            elapsed_time = time.time() - start_time
            self.stats["successful_calls"] += 1
            self.stats["total_time"] += elapsed_time
            
            # Log token usage if available
            if hasattr(response, "usage"):
                if hasattr(response.usage, "input_tokens"):
                    self.stats["total_tokens"] += response.usage.input_tokens
                if hasattr(response.usage, "output_tokens"):
                    self.stats["total_tokens"] += response.usage.output_tokens
            
            # Get the max tokens for this model
            max_tokens_value = get_max_tokens(self.model_name)
            logger.info(f"Tool call with {self.model_name} (max_tokens: {max_tokens_value}) completed in {elapsed_time:.2f} seconds")
            
            # Format the response for the progress output
            formatted_response = self._format_response_for_output(response)
            
            return {
                "response": response,
                "formatted_output": formatted_response,
                "elapsed_time": elapsed_time
            }
            
        except Exception as e:
            # Handle errors
            elapsed_time = time.time() - start_time
            self.stats["failed_calls"] += 1
            self.stats["total_time"] += elapsed_time
            
            error_message = f"Error calling tools with {self.model_name}: {str(e)}"
            logger.error(error_message)
            
            return {
                "error": error_message,
                "elapsed_time": elapsed_time
            }
    
    def _format_response_for_output(self, response: Message) -> str:
        """
        Format the response for the progress output.
        
        Args:
            response: The response from the model
            
        Returns:
            A formatted HTML string for the progress output
        """
        # Check if the response has content
        if not hasattr(response, "content") or not response.content:
            return "<p><em>No content in tool call response</em></p>"
        
        # Format the output
        output = f"<div class='tool-call-response'>"
        # Extract a readable model name (HAIKU/SONNET)
        if "haiku" in self.model_name.lower():
            model_display_name = "HAIKU"
        elif "sonnet" in self.model_name.lower():
            model_display_name = "SONNET"
        else:
            model_display_name = self.model_name.upper()
        output += f"<div class='tool-call-header'><strong>Using {model_display_name} for tool calls</strong></div>"
        output += f"<div class='tool-call-content'><strong>Tool Call with {model_display_name}:</strong>"
        
        # Process each content block
        has_tool_calls = False
        
        for block in response.content:
            if block.type == "text":
                if block.text.strip():
                    # Format text content
                    paragraphs = block.text.strip().split("\n\n")
                    for p in paragraphs:
                        if p.strip():
                            output += f"<p>{p.strip()}</p>"
            
            elif block.type == "tool_use":
                # Format tool use blocks
                has_tool_calls = True
                tool_name = block.name
                tool_input = json.dumps(block.input, indent=2)
                
                output += f"<div class='tool-call'>"
                output += f"<h4>Tool: {tool_name}</h4>"
                # output += f"<pre class='tool-input'>{tool_input}</pre>"
                output += f"</div>"
        
        if not has_tool_calls:
            output += "<p><em>No tool calls in response</em></p>"
            
        output += "</div></div>"
        return output
    
    def get_stats(self) -> Dict[str, Any]:
        """Get the current usage statistics."""
        return self.stats
    
    def reset_stats(self) -> None:
        """Reset the usage statistics."""
        self.stats = {
            "total_calls": 0,
            "successful_calls": 0,
            "failed_calls": 0,
            "total_tokens": 0,
            "total_time": 0
        }
        
    def _check_for_pruned_tool_references(self, messages: List[Dict]) -> bool:
        """Check if there are any references to pruned tool IDs in the messages.
        
        Args:
            messages: The conversation history
            
        Returns:
            True if pruned tool references were found, False otherwise
        """
        pruned_tool_referenced = False
        
        # Check the most recent messages first
        for message in reversed(messages[:10]):  # Only check the 10 most recent messages
            content = message.get("content", [])
            if not isinstance(content, list):
                continue
                
            for block in content:
                # Check for tool_result blocks referencing pruned tool IDs
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    tool_use_id = block.get("tool_use_id")
                    if tool_use_id in self._pruned_tool_ids:
                        logger.warning(f"Found reference to pruned tool ID: {tool_use_id}")
                        pruned_tool_referenced = True
                        break
                elif hasattr(block, "type") and block.type == "tool_result":
                    tool_use_id = getattr(block, "tool_use_id", None)
                    if tool_use_id in self._pruned_tool_ids:
                        logger.warning(f"Found reference to pruned tool ID: {tool_use_id}")
                        pruned_tool_referenced = True
                        break
                        
            if pruned_tool_referenced:
                break
                
        return pruned_tool_referenced
        
    def _extract_tool_name(self, messages: List[Dict]):
        """
        Extract the name of the tool being called from the messages.
        
        Args:
            messages: The conversation history
            
        Returns:
            The name of the tool being called, or None if no tool call is found
        """
        # Track the last tool called to prevent automatic task completion after validation
        self.last_tool_called = None
        # Look for the most recent assistant message with a tool call
        for message in reversed(messages):
            if message.get("role") != "assistant":
                continue
                
            content = message.get("content", [])
            if not isinstance(content, list):
                continue
                
            for block in content:
                # Handle dictionary-style blocks
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    tool_id = block.get("id")
                    tool_name = block.get("name")
                    
                    # Validate tool name exists in available tools
                    if tool_name not in self.available_functions:
                        logger.warning(f"Attempted to call undefined tool: {tool_name}. Ignoring tool call.")
                        continue
                    
                    # Check if the tool has already been executed
                    if tool_id in self._executed_tools or tool_name in self._executed_tools:
                        logger.info(f"Tool {tool_name} with ID {tool_id} has already been executed, skipping")
                        continue
                        
                    # Check if the tool ID is in the pruned set
                    if tool_id in self._pruned_tool_ids:
                        logger.info(f"Tool {tool_name} with ID {tool_id} was pruned from history, skipping")
                        continue
                        
                    # Check if the tool has an execution status
                    execution_status = block.get("execution_status")
                    if execution_status and execution_status.get("status") == "executing":
                        logger.info(f"Tool {tool_name} is already executing, skipping")
                        continue
                        
                    return tool_name
                # Handle object-style blocks (from Anthropic API)
                elif hasattr(block, "type") and block.type == "tool_use":
                    tool_id = getattr(block, "id", None)
                    tool_name = getattr(block, "name", None)
                    
                    # Validate tool name exists in available tools
                    if tool_name not in self.available_functions:
                        logger.warning(f"Attempted to call undefined tool: {tool_name}. Ignoring tool call.")
                        continue
                    
                    # Check if the tool has already been executed
                    if tool_id in self._executed_tools or tool_name in self._executed_tools:
                        logger.info(f"Tool {tool_name} with ID {tool_id} has already been executed, skipping")
                        continue
                        
                    # Check if the tool ID is in the pruned set
                    if tool_id in self._pruned_tool_ids:
                        logger.info(f"Tool {tool_name} with ID {tool_id} was pruned from history, skipping")
                        continue
                        
                    # Check if the tool has an execution status
                    if hasattr(block, "execution_status") and getattr(block.execution_status, "status", None) == "executing":
                        logger.info(f"Tool {tool_name} is already executing, skipping")
                        continue
                        
                    return tool_name
        
        # No valid tool call found
        return None
    
    # This line is now redundant as we moved it to the class level
    
    def _mark_tool_as_executing(self, messages: List[Dict], tool_name: Optional[str]) -> None:
        """
        Mark a tool as being executed to prevent duplicate calls.
        Instead of modifying the message objects directly, we track tool execution in a class variable.
        
        Args:
            messages: The conversation history
            tool_name: The name of the tool being executed
        """
        if not tool_name:
            return
            
        # Add the tool name to our executed tools set
        self._executed_tools.add(tool_name)
        logger.info(f"Marked tool {tool_name} as executing (using tracking set)")
        
        # We don't modify the message objects anymore to avoid API errors
    
    def register_pruned_tool_ids(self, tool_ids: Set[str]) -> None:
        """
        Register tool IDs that have been pruned from the conversation history.
        This allows the tool caller to handle references to pruned tool IDs gracefully.
        
        Args:
            tool_ids: A set of tool IDs that have been pruned
        """
        if not tool_ids:
            return
            
        # Add the tool IDs to our pruned set
        self._pruned_tool_ids.update(tool_ids)
        logger.info(f"Registered {len(tool_ids)} pruned tool IDs: {', '.join(list(tool_ids)[:5])}" + 
                   (f" and {len(tool_ids) - 5} more" if len(tool_ids) > 5 else ""))
    
    def _sanitize_messages(self, messages: List[Dict]) -> List[Dict]:
        """
        Sanitize messages to ensure they're JSON serializable.
        
        Args:
            messages: The original messages that may contain non-serializable objects
            
        Returns:
            A list of sanitized messages that are JSON serializable
        """
        # Use a list comprehension for better performance
        sanitized_messages = []
        
        for msg in messages:
            # Skip messages that don't have required fields
            if not msg or "role" not in msg:
                continue
                
            sanitized_msg = {"role": msg.get("role", "")}
            
            # Skip content processing if not present
            if "content" not in msg:
                sanitized_messages.append(sanitized_msg)
                continue
                
            content = msg["content"]
            
            # Fast path for string content
            if isinstance(content, str):
                sanitized_msg["content"] = [{"type": "text", "text": content}]
                sanitized_messages.append(sanitized_msg)
                continue
                
            # Handle list content
            if isinstance(content, list):
                sanitized_content = []
                filtered_tool_ids = set()  # Track IDs of filtered tools
                
                # First pass: identify filtered tool IDs
                for block in content:
                    if isinstance(block, dict):
                        if block.get("type") == "tool_use":
                            tool_name = block.get("name", "")
                            if tool_name not in self.available_functions:
                                filtered_tool_ids.add(block.get("id", ""))
                    elif hasattr(block, "type"):
                        if block.type == "tool_use":
                            tool_name = block.name
                            if tool_name not in self.available_functions:
                                filtered_tool_ids.add(block.id if hasattr(block, "id") else "")
                
                # Second pass: build sanitized content
                for block in content:
                    # Dictionary blocks (most common case)
                    if isinstance(block, dict):
                        # Only copy necessary fields to reduce memory usage
                        block_type = block.get("type")
                        if block_type == "text":
                            sanitized_content.append({"type": "text", "text": block.get("text", "")})
                        elif block_type == "tool_use":
                            # Validate that the tool exists before adding it to sanitized content
                            tool_name = block.get("name", "")
                            if tool_name in self.available_functions:
                                sanitized_content.append({
                                    "type": "tool_use",
                                    "id": block.get("id", f"tool_{len(sanitized_content)}"),
                                    "name": tool_name,
                                    "input": block.get("input", {})
                                })
                            else:
                                # Log the nonsense tool call
                                logger.warning(f"Filtering out nonsense tool call: {tool_name}")
                                # Add a text block instead explaining the issue
                                sanitized_content.append({
                                    "type": "text",
                                    "text": f"[Attempted to call undefined tool: {tool_name}. Please use only defined tools.]"
                                })
                        elif block_type == "tool_result":
                            # Only include tool_result if its tool_use wasn't filtered
                            tool_use_id = block.get("tool_use_id", "")
                            if tool_use_id not in filtered_tool_ids:
                                sanitized_content.append({
                                    "type": "tool_result",
                                    "tool_use_id": tool_use_id,
                                    "content": block.get("content", "")
                                })
                            else:
                                logger.debug(f"Filtering out tool_result for filtered tool: {tool_use_id}")
                        else:
                            # Copy other block types but remove execution_status
                            sanitized_block = {k: v for k, v in block.items() if k != "execution_status"}
                            sanitized_content.append(sanitized_block)
                    # Object-style blocks (from Anthropic API)
                    elif hasattr(block, "type"):
                        if block.type == "text":
                            sanitized_content.append({"type": "text", "text": block.text})
                        elif block.type == "tool_use":
                            # Validate that the tool exists before adding it to sanitized content
                            tool_name = block.name
                            if tool_name in self.available_functions:
                                sanitized_content.append({
                                    "type": "tool_use",
                                    "id": block.id if hasattr(block, "id") else f"tool_{len(sanitized_content)}",
                                    "name": tool_name,
                                    "input": block.input
                                })
                            else:
                                # Log the nonsense tool call
                                logger.warning(f"Filtering out nonsense tool call: {tool_name}")
                                # Add a text block instead explaining the issue
                                sanitized_content.append({
                                    "type": "text",
                                    "text": f"[Attempted to call undefined tool: {tool_name}. Please use only defined tools.]"
                                })
                        elif block.type == "tool_result":
                            # Only include tool_result if its tool_use wasn't filtered
                            tool_use_id = block.tool_use_id if hasattr(block, "tool_use_id") else ""
                            if tool_use_id not in filtered_tool_ids:
                                sanitized_content.append({
                                    "type": "tool_result",
                                    "tool_use_id": tool_use_id,
                                    "content": block.content if hasattr(block, "content") else ""
                                })
                            else:
                                logger.debug(f"Filtering out tool_result for filtered tool: {tool_use_id}")
                
                sanitized_msg["content"] = sanitized_content
            # Handle other types of content
            else:
                sanitized_msg["content"] = [{"type": "text", "text": str(content)}]
            
            sanitized_messages.append(sanitized_msg)
        
        return sanitized_messages

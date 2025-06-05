"""
Model selector for Anthropic API calls.

This module provides a way to select the appropriate Anthropic model for different tasks
without modifying the existing codebase.
"""

import os
from agents.base_agent.model_config import get_model_for_task, get_model_for_tool, get_default_model, get_advanced_model

# Default model if not specified
DEFAULT_MODEL = get_default_model()

class ModelSelector:
    """
    A utility class for selecting the appropriate model for different tasks and tools.
    """
    
    def __init__(self):
        """Initialize the model selector."""
        self.current_task = None
        self.current_tool = None
        self.override_model = None
    
    def set_task(self, task_type):
        """
        Set the current task type to determine which model to use.
        
        Args:
            task_type (str): The type of task being performed
        """
        self.current_task = task_type
        # Clear the current tool when setting a task
        self.current_tool = None
    
    def set_tool(self, tool_name):
        """
        Set the current tool to determine which model to use.
        Tool-specific model selection takes precedence over task-based selection.
        
        Args:
            tool_name (str): The name of the tool being used
        """
        self.current_tool = tool_name
    
    def override_with_model(self, model_name):
        """
        Override the model selection with a specific model name.
        This takes precedence over both task and tool-based selection.
        
        Args:
            model_name (str): The model name to use for all tasks and tools
        """
        self.override_model = model_name
    
    def reset_override(self):
        """Reset any model override and tool selection."""
        self.override_model = None
        self.current_tool = None
    
    def get_model(self):
        """
        Get the appropriate model name based on current override, tool, or task.
        Priority order: override > tool > task > default
        
        Returns:
            str: The model name to use
        """
        # If there's an override, use that (highest priority)
        if self.override_model:
            return self.override_model
        
        # If there's a current tool, get the model for that tool (second priority)
        if self.current_tool:
            return get_model_for_tool(self.current_tool)
        
        # If there's a current task, get the model for that task (third priority)
        if self.current_task:
            return get_model_for_task(self.current_task)
        
        # Otherwise, use the default model (lowest priority)
        return DEFAULT_MODEL

# Create a singleton instance
model_selector = ModelSelector()

def get_model_name(task_type=None, tool_name=None):
    """
    Get the appropriate model name for a task or tool.
    
    Args:
        task_type (str, optional): The type of task being performed
        tool_name (str, optional): The name of the tool being used
        
    Returns:
        str: The model name to use
    """
    if tool_name:
        # Tool-specific model selection takes precedence over task-based selection
        model_selector.set_tool(tool_name)
    elif task_type:
        model_selector.set_task(task_type)
    
    return model_selector.get_model()

def use_default_model():
    """
    Set the model selector to use the default model.
    
    Returns:
        str: The default model name
    """
    model_selector.override_with_model(get_default_model())
    return get_default_model()

def use_advanced_model():
    """
    Set the model selector to use the advanced model.
    
    Returns:
        str: The advanced model name
    """
    model_selector.override_with_model(get_advanced_model())
    return get_advanced_model()

def reset_model_selection():
    """Reset any model overrides."""
    model_selector.reset_override()

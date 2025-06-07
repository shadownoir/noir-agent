import os
import sys
from datetime import datetime
from flask import Flask, Blueprint, request, send_from_directory, render_template, jsonify

# Import from restructured modules
from agents import LOG_FILE
from agents.providers.llm import get_client, get_model_name
from agents.persona.coinex_persona import get_coinex_trader_base_prompt
from agents.tools.coinexFeature.definitions import tools, get_available_functions
from agents.base_agent.agent import CoderAgent, get_progress

# Initialize Anthropic client
anthropic_client = get_client()
MODEL_NAME = get_model_name()

# Initialize Flask app
app = Flask(__name__, 
            static_folder='static',
            template_folder='templates')

# Initialize the coder agent
base_agent = CoderAgent(
    anthropic_client=anthropic_client,
    model_name=MODEL_NAME,
    system_prompt=get_coinex_trader_base_prompt(),
    tools=tools,
    available_functions=get_available_functions(),
    log_file=LOG_FILE
)

# Make sure the progress dictionary is properly initialized
progress_data = get_progress()
progress_data["status"] = "idle"
progress_data["completed"] = False

# Default route to serve generated index.html or render a form
@app.route('/', methods=['GET', 'POST'])
def home():
    if request.method == 'POST':
        user_input = request.form.get('user_input')
        # Reset cache and token usage statistics for a new session
        from agents.providers.llm import reset_cache_stats
        reset_cache_stats()
        # Start the coder agent with the user's input
        base_agent.start_async(user_input)
        return render_template('progress.html', progress_output=get_progress()["output"])
    else:
        return render_template('index.html')

# Route to provide progress updates
@app.route('/progress')
def progress_status():
    progress_data = get_progress()
    return progress_data.get("output", "")

# Route to provide token statistics
@app.route('/token_stats')
def token_stats():
    try:
        from agents.providers.llm import get_cached_client
        
        # Get the cached client
        cached_client = get_cached_client()
        if not cached_client:
            return jsonify({"success": False, "message": "Cached client not available"})
        
        # Get the usage statistics
        stats = cached_client.get_usage_stats()
        if not stats:
            return jsonify({"success": False, "message": "No statistics available"})
        
        # Add current model information
        stats["current_model"] = base_agent.current_model if hasattr(base_agent, 'current_model') else MODEL_NAME
        
        # Get more accurate token counts from the agent's conversation history
        # This will reflect the actual pruned conversation state
        if hasattr(base_agent, 'estimate_token_count') and hasattr(base_agent, 'messages'):
            try:
                # Get the current messages from the agent
                current_messages = getattr(base_agent, 'messages', [])
                # Estimate tokens using the agent's built-in method
                estimated_tokens = base_agent.estimate_token_count(current_messages)
                
                # Use a more accurate input/output split based on message roles
                input_tokens = 0
                output_tokens = 0
                
                for msg in current_messages:
                    role = msg.get('role', '')
                    content = msg.get('content', [])
                    msg_tokens = 0
                    
                    # Estimate tokens for this message
                    if isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict) and 'text' in block:
                                msg_tokens += len(block.get('text', '')) * 0.25
                            elif hasattr(block, 'text'):
                                msg_tokens += len(getattr(block, 'text', '')) * 0.25
                    elif isinstance(content, str):
                        msg_tokens += len(content) * 0.25
                    
                    # Assign to input or output based on role
                    if role == 'user':
                        input_tokens += msg_tokens
                    elif role == 'assistant':
                        output_tokens += msg_tokens
                
                # Update stats with more accurate estimates
                stats["current_input_tokens"] = int(input_tokens)
                stats["current_output_tokens"] = int(output_tokens)
            except Exception as token_error:
                # Fallback to the previous estimation method if the new one fails
                progress_data = get_progress()
                output_text = progress_data.get("output", "")
                char_to_token_ratio = 0.25
                total_chars = len(output_text)
                estimated_tokens = int(total_chars * char_to_token_ratio)
                stats["current_input_tokens"] = int(estimated_tokens * 0.3)
                stats["current_output_tokens"] = int(estimated_tokens * 0.7)
                logger.warning(f"Error estimating tokens from messages: {token_error}")
        else:
            # Fallback to the previous estimation method
            progress_data = get_progress()
            output_text = progress_data.get("output", "")
            char_to_token_ratio = 0.25
            total_chars = len(output_text)
            estimated_tokens = int(total_chars * char_to_token_ratio)
            stats["current_input_tokens"] = int(estimated_tokens * 0.3)
            stats["current_output_tokens"] = int(estimated_tokens * 0.7)
        
        # Add cost estimation
        # Cost rates per million tokens (approximate values)
        cost_rates = {
            "claude-3-7-sonnet-20250219": {"input": 3.0, "output": 15.0},  # $3 per 1M input tokens, $15 per 1M output tokens
            "claude-3-5-sonnet-20240620": {"input": 3.0, "output": 15.0},
            "claude-3-haiku-20240307": {"input": 0.25, "output": 1.25},  # $0.25 per 1M input tokens, $1.25 per 1M output tokens
            "default": {"input": 3.0, "output": 15.0}  # Default to Sonnet pricing
        }
        
        # Get the appropriate cost rate based on the current model
        current_model = stats["current_model"].lower()
        cost_rate = cost_rates.get(current_model, cost_rates["default"])
        
        # Calculate estimated costs (in USD)
        input_cost = (stats["input_tokens"] / 1000000) * cost_rate["input"]
        output_cost = (stats["output_tokens"] / 1000000) * cost_rate["output"]
        current_input_cost = (stats["current_input_tokens"] / 1000000) * cost_rate["input"]
        current_output_cost = (stats["current_output_tokens"] / 1000000) * cost_rate["output"]
        
        # Add cost information to stats
        stats["cost"] = {
            "input_cost": round(input_cost, 6),
            "output_cost": round(output_cost, 6),
            "total_cost": round(input_cost + output_cost, 6),
            "current_input_cost": round(current_input_cost, 6),
            "current_output_cost": round(current_output_cost, 6),
            "current_total_cost": round(current_input_cost + current_output_cost, 6),
            "currency": "USD"
        }
        
        return jsonify({"success": True, "stats": stats})
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"Error in token_stats: {error_details}")
        return jsonify({"success": False, "message": str(e)})

# Route to handle additional input from the progress page
@app.route('/additional_input', methods=['POST'])
def additional_input():
    try:
        # Get form data with proper error handling
        user_input = request.form.get('additional_input', '')
        input_type = request.form.get('input_type', 'continue')
        
        # Validate input
        if not user_input or not user_input.strip():
            return jsonify({"success": False, "message": "Input cannot be empty"})
        
        # Get the current progress data with a backup copy
        progress_data = get_progress()
        original_progress = progress_data.copy()  # Backup for error recovery
        
        # If starting a new task, reset everything
        if input_type == 'new':
            try:
                # Reset cache and token usage statistics
                from agents.providers.llm import reset_cache_stats
                reset_cache_stats()
                
                # Reset progress data
                progress_data["status"] = "idle"
                progress_data["completed"] = False
                progress_data["iteration"] = 0
                progress_data["output"] = ""
                
                # Reset task start time
                progress_data["start_time"] = datetime.now().isoformat()
                progress_data["end_time"] = None
                
                # Start the coder agent with the new input
                base_agent.start_async(user_input)
                return jsonify({"success": True, "message": "New task started"})
            except Exception as task_error:
                # Restore original progress data on error
                for key, value in original_progress.items():
                    progress_data[key] = value
                raise task_error
        else:  # Continue current task
            try:
                # Format the additional input to be displayed in the progress
                current_output = progress_data.get("output", "")
                formatted_input = f"\n<strong>Additional Input:</strong>\n<p>{user_input}</p>\n"
                
                # If the task is already completed, we need to restart it
                if progress_data.get("completed", False):
                    # Reset the progress state but keep the output
                    progress_data["status"] = "running"
                    progress_data["completed"] = False
                    progress_data["iteration"] = 0
                    progress_data["output"] = current_output + formatted_input
                    
                    # Reset task timer for the continuation
                    progress_data["start_time"] = datetime.now().isoformat()
                    progress_data["end_time"] = None
                    
                    # Start the agent with the additional input
                    base_agent.start_async(user_input)
                else:
                    # Just add the additional input to the progress output
                    progress_data["output"] = current_output + formatted_input
                    
                    # If the agent is not already running, start it
                    if progress_data.get("status", "idle") != "running":
                        base_agent.start_async(user_input)
                
                return jsonify({"success": True, "message": "Input added successfully"})
            except Exception as continue_error:
                # Restore original progress data on error
                for key, value in original_progress.items():
                    progress_data[key] = value
                raise continue_error
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"Error in additional_input: {error_details}")
        return jsonify({"success": False, "message": str(e)})

# Flask will automatically serve static files from the static folder

# Simplified main.py file that uses the base_agent module

if __name__ == '__main__':
    # Start the Flask app
    app.run(host='0.0.0.0', port=8)

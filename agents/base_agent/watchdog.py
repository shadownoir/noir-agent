"""
Watchdog module for monitoring the coder agent.
This module provides functionality to detect and recover from situations where the agent gets stuck.
"""

import time
import threading
import logging
from datetime import datetime, timedelta
from agents.providers.llm import get_cached_client
from agents import WATCHDOG_CONFIG

# Configure logging
import os

# Create logs directory if it doesn't exist
logs_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'logs')
os.makedirs(logs_dir, exist_ok=True)

# Configure logging with more detailed format
logging.basicConfig(
    level=logging.INFO,  # Set to DEBUG for more detailed logs
    format='%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(logs_dir, 'watchdog.log')),
        logging.StreamHandler()  # Also log to console
    ]
)
logger = logging.getLogger('agent_watchdog')

class AgentWatchdog:
    """
    Watchdog class that monitors the coder agent and ensures it doesn't get stuck.
    It periodically checks the agent's progress and takes recovery actions if needed.
    """
    
    def __init__(self, progress_dict, max_inactivity_time=None, check_interval=None, agent=None):
        """
        Initialize the watchdog with the agent's progress dictionary.
        
        Args:
            progress_dict: Reference to the agent's progress dictionary
            max_inactivity_time: Maximum time (in seconds) allowed without progress before intervention
            check_interval: Time interval (in seconds) for checking agent status
            agent: Reference to the agent instance for accessing model information
        """
        self.progress_dict = progress_dict
        self.max_inactivity_time = max_inactivity_time or WATCHDOG_CONFIG["max_inactivity_time"]
        self.check_interval = check_interval or WATCHDOG_CONFIG["check_interval"]
        self.last_iteration = 0
        self.last_activity_time = datetime.now()
        self.running = False
        self.thread = None
        self.recovery_count = 0
        self.max_recovery_attempts = WATCHDOG_CONFIG["max_recovery_attempts"]
        self.recovery_actions = []
        self.agent = agent  # Store reference to the agent
        
    def start(self):
        """Start the watchdog monitoring thread."""
        if self.running:
            return
            
        self.running = True
        self.last_activity_time = datetime.now()
        self.last_iteration = self.progress_dict.get("iteration", 0)
        self.thread = threading.Thread(target=self._monitor_loop)
        self.thread.daemon = True
        self.thread.start()
        logger.info("Watchdog started monitoring agent")
        
    def stop(self):
        """Stop the watchdog monitoring thread."""
        self.running = False
        if self.thread:
            self.thread.join(timeout=2)
        logger.info("Watchdog stopped")
        
    def _monitor_loop(self):
        """Main monitoring loop that checks agent progress periodically."""
        while self.running:
            try:
                self._check_agent_status()
            except Exception as e:
                logger.error(f"Error in watchdog monitoring: {str(e)}")
            
            time.sleep(self.check_interval)
    
    def _check_agent_status(self):
        """Check if the agent is making progress and take recovery actions if needed."""
        # Fast path: Check completion status first to avoid unnecessary work
        if self.progress_dict.get("completed", False) or self.progress_dict.get("status", "") == "completed":
            # Verify this is a legitimate completion by checking for completion indicators
            output = self.progress_dict.get("output", "")
            has_completion_indicators = any([
                "Task completed successfully" in output[-1000:],
                "All requirements have been implemented" in output[-1000:],
                "Code generation complete" in output[-1000:]
            ])
            
            if has_completion_indicators:
                logger.info("Task is marked as completed with valid indicators, stopping watchdog")
                self.stop()
                return
            else:
                # This might be a false completion - log but continue monitoring
                logger.warning("Task marked as completed but no completion indicators found - continuing to monitor")
                # Reset the completion status to allow the task to continue
                self.progress_dict["completed"] = False
                if self.progress_dict.get("status", "") == "completed":
                    self.progress_dict["status"] = "in_progress"
            
        current_time = datetime.now()
        current_iteration = self.progress_dict.get("iteration", 0)
        
        # Only log detailed state periodically (every 3 checks) to reduce overhead
        if hasattr(self, '_log_counter'):
            self._log_counter += 1
        else:
            self._log_counter = 0
            
        if self._log_counter % 3 == 0:
            self._log_agent_state()
        
        # Check for progress by comparing iterations
        if self.progress_dict.get("status", "") == "running" and current_iteration == self.last_iteration:
            time_since_last_activity = (current_time - self.last_activity_time).total_seconds()
            
            # Only take action if we've been inactive for too long
            if time_since_last_activity > self.max_inactivity_time:
                logger.warning(f"Agent appears stuck at iteration {current_iteration} for {time_since_last_activity:.1f} seconds")
                
                # Only capture detailed snapshot for serious stalls
                if time_since_last_activity > self.max_inactivity_time * 1.5:
                    self._capture_agent_snapshot()
                
                # Perform recovery action
                self._perform_recovery_action()
                
                # Update the last activity time to prevent immediate re-triggering
                self.last_activity_time = datetime.now()
        
        # Update the last iteration if it has changed
        elif current_iteration != self.last_iteration:
            logger.info(f"Agent progressed to iteration {current_iteration}")
            self.last_iteration = current_iteration
            self.last_activity_time = current_time
            self.recovery_count = 0  # Reset recovery count on successful progress
    
    def _log_agent_state(self):
        """Log detailed information about the agent's current state."""
        try:
            # Get basic state information
            status = self.progress_dict.get("status", "unknown")
            iteration = self.progress_dict.get("iteration", 0)
            completed = self.progress_dict.get("completed", False)
            
            # Get the last few lines of output to see what the agent was doing
            output = self.progress_dict.get("output", "")
            last_output_lines = output.split("\n")[-10:] if output else []
            
            # Log basic state
            logger.debug(f"Agent state: status={status}, iteration={iteration}, completed={completed}")
            
            # Log token usage statistics
            self._log_token_usage()
            
            # Check if there are any recent errors in the output
            error_indicators = ["error", "exception", "failed", "timeout", "stuck"]
            recent_errors = [line for line in last_output_lines if any(indicator in line.lower() for indicator in error_indicators)]
            
            if recent_errors:
                logger.warning(f"Potential errors found in recent output: {recent_errors}")
                
            # Check for patterns that might indicate stalling
            if status == "running" and not completed:
                # Check if output has changed since last check
                current_output_hash = hash(output[-1000:] if len(output) > 1000 else output)
                if hasattr(self, '_last_output_hash') and self._last_output_hash == current_output_hash:
                    logger.warning("Output hasn't changed since last check")
                self._last_output_hash = current_output_hash
                
        except Exception as e:
            logger.error(f"Error logging agent state: {str(e)}")
    
    def _log_token_usage(self):
        """Log token usage statistics from the cached client - optimized for efficiency."""
        # Only log token usage periodically to reduce overhead
        if not hasattr(self, '_token_log_counter'):
            self._token_log_counter = 0
        else:
            self._token_log_counter += 1
            
        # Only log every 5 checks to reduce overhead
        if self._token_log_counter % 5 != 0:
            return
            
        try:
            # Get the cached client
            cached_client = get_cached_client()
            if not cached_client:
                return
                
            # Get the usage statistics
            stats = cached_client.get_usage_stats()
            if not stats:
                return
                
            # Extract key metrics
            total_requests = stats.get("total_requests", 0)
            cache_hits = stats.get("cache_hits", 0)
            input_tokens = stats.get("input_tokens", 0)
            output_tokens = stats.get("output_tokens", 0)
            
            # Only log if we have meaningful data
            if total_requests == 0 and input_tokens == 0 and output_tokens == 0:
                return
                
            # Calculate cache hit rate
            cache_hit_rate = (cache_hits / max(total_requests, 1)) * 100
            
            # Log a single, compact message with the most important metrics
            logger.info(f"Token usage: {input_tokens:,} input, {output_tokens:,} output | "
                       f"Requests: {total_requests} (cache hit rate: {cache_hit_rate:.1f}%)")
            
            # Only log detailed model info if we have an agent reference
            if self.agent is not None:
                current_model = getattr(self.agent, 'current_model', None)
                if current_model:
                    logger.info(f"Current model: {current_model}")
                    
        except Exception as e:
            # Avoid verbose error logging for token usage
            logger.debug(f"Error logging token usage: {str(e)}")
    
    def _capture_agent_snapshot(self):
        """Capture a detailed snapshot of the agent's state when stalling is detected."""
        try:
            snapshot = {
                "time": datetime.now().isoformat(),
                "status": self.progress_dict.get("status"),
                "iteration": self.progress_dict.get("iteration"),
                "completed": self.progress_dict.get("completed"),
                "last_activity": self.last_activity_time.isoformat(),
                "elapsed_since_activity": (datetime.now() - self.last_activity_time).total_seconds(),
                "recovery_count": self.recovery_count
            }
            
            # Capture the last part of the output to see what was happening
            output = self.progress_dict.get("output", "")
            snapshot["recent_output"] = output[-2000:] if len(output) > 2000 else output
            
            # Log the snapshot
            logger.critical(f"AGENT STALL SNAPSHOT: {snapshot}")
            
            # Save snapshot to a file for later analysis
            try:
                import json
                snapshot_file = os.path.join(logs_dir, f'stall_snapshot_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json')
                with open(snapshot_file, 'w') as f:
                    json.dump(snapshot, f, indent=2)
                logger.info(f"Saved stall snapshot to {snapshot_file}")
            except Exception as e:
                logger.error(f"Failed to save stall snapshot: {str(e)}")
                
        except Exception as e:
            logger.error(f"Error capturing agent snapshot: {str(e)}")
    
    def _perform_recovery_action(self):
        """Perform recovery actions when the agent is stuck."""
        self.recovery_count += 1
        
        # Collect thread stack traces for debugging
        self._collect_thread_stacks()
        
        if self.recovery_count > self.max_recovery_attempts:
            logger.error("Maximum recovery attempts reached. Agent may be permanently stuck.")
            self._emergency_recovery()
            return
            
        logger.info(f"Performing recovery action (attempt {self.recovery_count})")
        
        # Add a recovery message to the output
        recovery_message = (
            f"<strong>Watchdog Recovery:</strong>\n"
            f"<p>Agent appears to be stuck. Attempting recovery (try {self.recovery_count}/{self.max_recovery_attempts}).</p>\n"
            f"<p>Diagnostic information has been logged to help identify the issue.</p>\n"
        )
        
        current_output = self.progress_dict.get("output", "")
        self.progress_dict["output"] = current_output + recovery_message
        
        # Record this recovery action with detailed diagnostics
        recovery_info = {
            "time": datetime.now().isoformat(),
            "attempt": self.recovery_count,
            "last_iteration": self.last_iteration,
            "agent_status": self.progress_dict.get("status"),
            "elapsed_since_activity": (datetime.now() - self.last_activity_time).total_seconds()
        }
        
        # Try to determine what stage the agent is stuck in
        output = self.progress_dict.get("output", "")
        if "Tool Call:" in output[-1000:] and "Tool Result" not in output[-1000:]:
            recovery_info["stuck_at"] = "tool_call_execution"
            logger.warning("Agent appears stuck during tool call execution")
        elif "Tool Result" in output[-1000:] and "LLM Response:" not in output[-500:]:
            recovery_info["stuck_at"] = "waiting_for_llm_after_tool"
            logger.warning("Agent appears stuck waiting for LLM response after tool call")
        elif "Iteration" in output[-1000:] and "LLM Response:" not in output[-500:]:
            recovery_info["stuck_at"] = "waiting_for_first_llm_response"
            logger.warning("Agent appears stuck waiting for first LLM response in iteration")
        else:
            recovery_info["stuck_at"] = "unknown"
            logger.warning("Could not determine where agent is stuck")
        
        self.recovery_actions.append(recovery_info)
        logger.info(f"Recovery info: {recovery_info}")
        
        # Force increment the iteration counter to trigger continuation
        self.progress_dict["iteration"] = self.last_iteration + 1
        
    def _collect_thread_stacks(self):
        """Collect stack traces from all threads for debugging."""
        try:
            import sys
            import traceback
            
            logger.debug("Collecting thread stack traces")
            
            # Get all thread stacks
            thread_stacks = {}
            for thread_id, frame in sys._current_frames().items():
                stack = traceback.format_stack(frame)
                thread_stacks[thread_id] = ''.join(stack)
            
            # Log the stacks of all threads
            for thread_id, stack in thread_stacks.items():
                thread_name = "Unknown"
                for t in threading.enumerate():
                    if t.ident == thread_id:
                        thread_name = t.name
                        break
                
                # Only log if the stack contains relevant information
                if any(keyword in stack for keyword in ["agent", "anthropic", "llm", "claude", "messages", "tool"]):
                    logger.warning(f"Thread {thread_id} ({thread_name}) stack:\n{stack}")
            
            # Save detailed thread info to a file
            thread_file = os.path.join(logs_dir, f'thread_stacks_{datetime.now().strftime("%Y%m%d_%H%M%S")}.txt')
            with open(thread_file, 'w') as f:
                f.write(f"Thread stacks at {datetime.now().isoformat()}\n\n")
                for thread_id, stack in thread_stacks.items():
                    thread_name = "Unknown"
                    for t in threading.enumerate():
                        if t.ident == thread_id:
                            thread_name = t.name
                            break
                    f.write(f"Thread {thread_id} ({thread_name}):\n{stack}\n\n")
            
            logger.info(f"Saved thread stacks to {thread_file}")
            
        except Exception as e:
            logger.error(f"Error collecting thread stacks: {str(e)}")
        
    def _emergency_recovery(self):
        """Emergency recovery when multiple standard recovery attempts have failed."""
        logger.critical("Performing emergency recovery")
        
        # Check if we're in the middle of a generation
        output = self.progress_dict.get("output", "")
        in_generation = any([
            "Generating code" in output[-1000:],
            "Working on implementation" in output[-1000:],
            "Writing code" in output[-1000:]
        ])
        
        if in_generation:
            # Don't mark as completed if we're in the middle of generation
            logger.warning("Emergency recovery triggered during active generation - attempting to continue")
            
            # Add warning message but don't mark as completed
            warning_message = (
                f"<h2>Watchdog Warning</h2>\n"
                f"<p>The agent appears to be stuck during code generation after "
                f"{self.max_recovery_attempts} recovery attempts. Attempting to continue.</p>\n"
                f"<p>If the issue persists, you may need to restart the task.</p>\n"
            )
            
            current_output = self.progress_dict.get("output", "")
            self.progress_dict["output"] = current_output + warning_message
            
            # Reset recovery count to allow more attempts
            self.recovery_count = max(1, self.recovery_count // 2)
            
            # Force a significant iteration jump to try to break out of loops
            self.progress_dict["iteration"] = self.last_iteration + 5
        else:
            # Mark task as completed to prevent infinite loops
            self.progress_dict["status"] = "completed"
            self.progress_dict["completed"] = True
            
            # Add emergency message to output
            emergency_message = (
                f"<h2>Emergency Recovery</h2>\n"
                f"<p>The agent encountered a critical issue and could not continue after "
                f"{self.max_recovery_attempts} recovery attempts. The task has been marked as completed.</p>\n"
                f"<p>Please check the logs and consider restarting the task.</p>\n"
            )
            
            current_output = self.progress_dict.get("output", "")
            self.progress_dict["output"] = current_output + emergency_message
        
    def get_status(self):
        """Return the current status of the watchdog."""
        return {
            "running": self.running,
            "last_iteration": self.last_iteration,
            "last_activity_time": self.last_activity_time.isoformat(),
            "recovery_count": self.recovery_count,
            "recovery_actions": self.recovery_actions
        }

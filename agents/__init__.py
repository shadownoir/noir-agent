import os

# Watchdog settings
WATCHDOG_CONFIG = {
    "max_inactivity_time": 120 * 60,          # 5 minutes without progress
    "check_interval": 1 * 60,                # Check every 60 seconds
    "max_recovery_attempts": 3           # Maximum number of recovery attempts before emergency recovery
}

AGENT_COINEX = {
    "name": "coinex",
    "docs": False,
}

AGENT_COINEX_FUTURE = {
    "name": "coinex_future",
    "docs": False,
}

# Agent config
AGENT_CONFIG = {
    "stall_timeout": 120 * 60,              # 120 minutes for stall detection in main loop
    "max_iterations": 1000,                 # Maximum number of iterations
    "sleep_time": 1.0,                      # Sleep time between iterations
    "max_tokens": 8192,                     # Maximum tokens for model response (32k)
    "agent": AGENT_COINEX_FUTURE["name"],   # Default agent is fullstack agent
    "ui_eslint": False,                     # UI ESLint is disabled by default
}

BASE_DIR = "./"
LOG_FILE = os.path.join(BASE_DIR, "TheNoirAgent_log.json")
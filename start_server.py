
#!/usr/bin/env python3
"""
NoirAgent Server Startup Script
This script sets up a virtual environment, installs requirements,
and then starts the application. Works on Windows, macOS, and Linux.
"""

import os
import sys
import platform
import subprocess
import shutil
import json
import argparse

def print_step(message):
    """Print a formatted step message"""
    print(f"\n\033[1;34m==> {message}\033[0m")

def print_success(message):
    """Print a formatted success message"""
    print(f"\033[1;32m✓ {message}\033[0m")

def print_error(message):
    """Print a formatted error message"""
    print(f"\033[1;31m✗ {message}\033[0m")

def run_command(command, shell=False):
    """Run a command and return its success status"""
    try:
        if isinstance(command, str) and shell:
            process = subprocess.run(command, shell=True, check=True)
        else:
            process = subprocess.run(command, check=True)
        return True
    except subprocess.CalledProcessError as e:
        print_error(f"Command failed with exit code {e.returncode}")
        print(f"Command: {' '.join(command) if isinstance(command, list) else command}")
        return False
    except Exception as e:
        print_error(f"Error executing command: {e}")
        return False

def is_venv_active():
    """Check if a virtual environment is already active"""
    return hasattr(sys, 'real_prefix') or (hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix)

def main():
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='Start the NoirAgent server')
    parser.add_argument('--api', action='store_true', help='Start the FastAPI server instead of Flask')
    parser.add_argument('--port', type=int, default=None, help='Port to run the server on')
    args = parser.parse_args()
    
    # Detect operating system
    system = platform.system()
    print_step(f"Detected operating system: {system}")
    
    # Set variables based on OS
    if system == "Windows":
        venv_dir = "venv"
        python_executable = os.path.join(venv_dir, "Scripts", "python.exe")
        pip_executable = os.path.join(venv_dir, "Scripts", "pip.exe")
        activate_script = os.path.join(venv_dir, "Scripts", "activate")
    else:  # macOS or Linux
        venv_dir = "venv"
        python_executable = os.path.join(venv_dir, "bin", "python")
        pip_executable = os.path.join(venv_dir, "bin", "pip")
        activate_script = os.path.join(venv_dir, "bin", "activate")
    
    # Check if we're already in a virtual environment
    if is_venv_active():
        print_step("Already running in a virtual environment")
        python_executable = sys.executable
        pip_executable = os.path.join(os.path.dirname(sys.executable), "pip")
    else:
        # Create virtual environment if it doesn't exist
        if not os.path.exists(venv_dir):
            print_step("Creating virtual environment")
            if not run_command([sys.executable, "-m", "venv", venv_dir]):
                print_error("Failed to create virtual environment")
                return 1
            print_success("Virtual environment created")
        else:
            print_step("Virtual environment already exists")
        
        # Activate virtual environment
        print_step("Activating virtual environment")
        if system == "Windows":
            os.environ["PATH"] = os.path.abspath(os.path.join(venv_dir, "Scripts")) + os.pathsep + os.environ["PATH"]
        else:
            # Source the activate script for Unix-like systems
            activate_cmd = f"source {activate_script}"
            print(f"To activate the environment manually, run: {activate_cmd}")
    
    # Install requirements
    print_step("Installing requirements")
    if not run_command([python_executable, "-m", "pip", "install", "-r", "requirements.txt"]):
        print_error("Failed to install requirements")
        return 1
    
    # Install FastAPI dependencies if needed
    if args.api:
        print_step("Installing FastAPI dependencies")
        fastapi_deps = ["fastapi", "uvicorn", "pydantic"]
        for dep in fastapi_deps:
            if not run_command([python_executable, "-m", "pip", "install", dep]):
                print_error(f"Failed to install {dep}")
                return 1
    
    print_success("Requirements installed")
    
    # Run the application
    if args.api:
        print_step("Starting the FastAPI server")
        cmd = [python_executable, "fastapi_server.py"]
        if args.port:
            cmd.extend(["--port", str(args.port)])
    else:
        print_step("Starting the Flask server")
        cmd = [python_executable, "main.py"]
        if args.port:
            cmd.extend(["--port", str(args.port)])
    
    if system == "Windows":
        success = run_command(cmd)
    else:
        # Use subprocess with shell=True for Unix-like systems
        cmd_str = " ".join(cmd)
        success = run_command(cmd_str, shell=True)
    
    if not success:
        print_error("Failed to start the server")
        return 1
    
    print_success("Server started successfully")
    return 0

if __name__ == "__main__":
    sys.exit(main())

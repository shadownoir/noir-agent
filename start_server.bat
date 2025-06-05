@echo off
echo Starting TheNoir Agent Server...

:: Check if venv exists, if not create it
if not exist venv (
    echo Creating virtual environment...
    python -m venv venv
)

:: Run the start_server.py script using the Python from the virtual environment
venv\Scripts\python start_server.py
pause

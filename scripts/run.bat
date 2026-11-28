@echo off
rem Creates a virtual environment, installs NoirAgent and starts the web UI (http://127.0.0.1:5050).
python "%~dp0run.py" %*
pause

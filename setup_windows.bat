@echo off
REM One-time setup: creates a virtual environment and installs packages.
cd /d "%~dp0"
py -3.11 -m venv .venv || python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m scripts.preprocess
echo.
echo Setup finished. Double-click run_app.bat to start RaahiRoute.
pause

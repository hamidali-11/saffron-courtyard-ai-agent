@echo off
cd /d "%~dp0"
py -3.11 -m venv .venv
if errorlevel 1 py -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if not exist .env copy .env.example .env
echo.
echo Setup complete. Edit .env to add your AI API key and change admin password.
pause

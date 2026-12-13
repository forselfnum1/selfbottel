@echo off
cd /d "%~dp0"
echo ============================================
echo   Telegram Selfbot - Running...
echo   Keep this window open while using the bot.
echo ============================================
echo.
".\.venv\Scripts\python.exe" main.py
echo.
echo Selfbot stopped.
pause

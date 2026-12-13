@echo off
cd /d "%~dp0"
echo ============================================
echo   Telegram Selfbot - Step 1: Account Login
echo ============================================
echo.
echo Please enter your phone number with +98 (example: +989123456789)
echo Then enter the login code sent to your Telegram app.
echo.
".\.venv\Scripts\python.exe" session_gen.py
echo.
pause

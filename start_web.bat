@echo off
cd /d "%~dp0"
myenv\Scripts\python.exe start.py
echo.
echo Server stopped. Press any key to exit.
pause

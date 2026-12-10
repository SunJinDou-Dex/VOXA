@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" goto :run
echo Please run install.bat first.
pause
exit /b 1
:run
start "" ".venv\Scripts\pythonw.exe" "%~dp0VOXA.py"

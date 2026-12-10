@echo off
setlocal
cd /d "%~dp0"
echo ==============================================
echo   VOXA - setup for running from source code
echo ==============================================
echo.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if defined PY goto :havepy
where python >nul 2>nul && set "PY=python"
if defined PY goto :havepy
echo Python was not found.
echo Please install Python 3.10 or newer from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" in the setup.
echo Then start this file again.
pause
exit /b 1
:havepy
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if not exist ".venv\Scripts\python.exe" goto :venvfail
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install --upgrade -r requirements.txt
if errorlevel 1 goto :pipfail
echo.
echo Basic installation finished: Edge voices and ElevenLabs are ready.
echo.
choice /C YN /M "Also install the offline voices (Piper, Kokoro)?"
if errorlevel 2 goto :done
".venv\Scripts\python.exe" -m pip install --upgrade piper-tts
if errorlevel 1 goto :piperfail
echo Add-on for the Chinese Piper voice ...
".venv\Scripts\python.exe" -m pip install --upgrade "unicode-rbnf>=2.4,<3" "sentence-stream>=1.2.1,<2" "transformers>=4,<6"
".venv\Scripts\python.exe" -m pip install --upgrade --no-deps "g2pW>=0.1.1,<1"
echo Add-on for the Kokoro voices (German pronunciation) ...
".venv\Scripts\python.exe" -m pip install --upgrade "phonemizer-fork>=3.3" "espeakng-loader>=0.2"
".venv\Scripts\python.exe" -m pip install --no-deps --ignore-requires-python "https://github.com/semidark/misaki/archive/6d252a2e02f3b030f22f56686f1a73786c16ffc8.zip#sha256=5a2f538b63b2dea9d0f3d81e730bb05d20db2c81504a755de49da671c7800c02"
if not exist voices mkdir voices
echo.
echo Download freely usable voices - licences: see VOICE-LICENSES.md
echo   A = all 39 voices for 10 languages, approx. 2.4 GB
echo   B = basic set German and English, approx. 250 MB
choice /C AB /M "Choice"
if errorlevel 2 goto :basicvoices
".venv\Scripts\python.exe" VOXA.py --download-piper
goto :done
:basicvoices
".venv\Scripts\python.exe" VOXA.py --download-piper de_DE-thorsten-medium de_DE-kerstin-medium en_GB-cori-high en_US-norman-medium
goto :done
:piperfail
echo Piper could not be installed - Edge and ElevenLabs still work.
goto :done
:venvfail
echo The Python environment could not be created.
pause
exit /b 1
:pipfail
echo Installing the packages failed - check the internet connection and start again.
pause
exit /b 1
:done
echo.
echo Done! Start the program with start.bat
pause

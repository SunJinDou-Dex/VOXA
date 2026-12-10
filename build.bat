@echo off
rem ==========================================================================
rem  VOXA - build the application (PyInstaller, one-folder)
rem  Usage:   build.bat            (window stays open at the end)
rem           build.bat /nopause   (for scripts, e.g. release.bat)
rem  Result:  dist\Voxa\Voxa.exe
rem  Exit codes: 10 Python missing  11 venv  12 wrong Python version
rem              13 packages  14 project file missing  15 PyInstaller  16/17 bad result
rem ==========================================================================
setlocal EnableExtensions
set "PAUSE_AT_END=1"
if /i "%~1"=="/nopause" set "PAUSE_AT_END="
cd /d "%~dp0"
set "ROOT=%~dp0"
set "VENV=%ROOT%.venv-build"
set "VPY=%VENV%\Scripts\python.exe"
set "PYTHONUTF8=1"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
echo ==============================================
echo   VOXA - build
echo   Project: %ROOT%
echo ==============================================

rem --- 1. find Python 3.14 (64-bit) ---
set "PYCMD="
where py >nul 2>nul
if not errorlevel 1 (
    py -3.14 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PYCMD=py -3.14"
)
if defined PYCMD goto :havepy
where python >nul 2>nul
if errorlevel 1 goto :err_nopy
python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,14) else 1)" >nul 2>nul
if errorlevel 1 goto :err_nopy
set "PYCMD=python"
:havepy
echo [1/6] Python: %PYCMD%

rem --- 2. isolated build environment ---
if exist "%VPY%" goto :venvok
echo [2/6] Creating the build environment: %VENV%
%PYCMD% -m venv "%VENV%"
if errorlevel 1 goto :err_venv
:venvok
"%VPY%" -c "import sys, tkinter; sys.exit(0 if sys.version_info[:2]==(3,14) and sys.maxsize>2**32 else 1)"
if errorlevel 1 goto :err_pyver
echo [2/6] Build environment ready.

rem --- 3. dependencies (pinned versions) ---
echo [3/6] Installing build dependencies ...
"%VPY%" -m pip install -r "%ROOT%requirements-build.txt"
if errorlevel 1 goto :err_pip
"%VPY%" -m pip install --no-deps --ignore-requires-python -r "%ROOT%requirements-build-nodeps.txt"
if errorlevel 1 goto :err_pip
"%VPY%" -c "import edge_tts, piper, onnxruntime, misaki.de, misaki.espeak, espeakng_loader, sv_ttk, imageio_ffmpeg, transformers, PyInstaller"
if errorlevel 1 goto :err_pip

rem --- 4. check project files ---
echo [4/6] Checking project files ...
for %%F in ("VOXA.py" "pyinstaller.spec" "icon.ico" "pronunciation.txt" "edge_voices.json" "VOICE-LICENSES.md" "README.txt" "LICENSE.txt" "THIRD-PARTY-NOTICES.txt" "CHANGELOG.md" "PRIVACY.txt") do (
    if not exist "%ROOT%%%~F" (
        set "MISSING=%%~F"
        goto :err_missing
    )
)
for %%D in ("lang" "ui" "images" "voices") do (
    if not exist "%ROOT%%%~D\" (
        set "MISSING=%%~D\"
        goto :err_missing
    )
)
"%VPY%" -m py_compile "%ROOT%VOXA.py"
if errorlevel 1 goto :err_syntax

rem --- 5. PyInstaller ---
echo [5/6] Building with PyInstaller (takes a few minutes) ...
"%VPY%" -m PyInstaller --noconfirm --clean --log-level WARN "%ROOT%pyinstaller.spec"
if errorlevel 1 goto :err_pyi

rem --- 6. check the result ---
echo [6/6] Checking the result ...
for %%F in ("dist\Voxa\Voxa.exe" "dist\Voxa\voxa-cli.exe" "dist\Voxa\_internal" "dist\Voxa\lang\de.json" "dist\Voxa\ui\dark\card.png" "dist\Voxa\licenses\PACKAGES.txt") do (
    if not exist "%ROOT%%%~F" (
        set "MISSING=%%~F"
        goto :err_result
    )
)
"%ROOT%dist\Voxa\voxa-cli.exe" --version
if errorlevel 1 goto :err_start
echo.
echo Build successful: %ROOT%dist\Voxa\Voxa.exe
echo Full test:  dist\Voxa\voxa-cli.exe --selftest full
set "RC=0"
goto :end

:err_nopy
echo ERROR: Python 3.14 - 64-bit - was not found.
echo Please install it from https://www.python.org/downloads/ and start again.
set "RC=10" & goto :end
:err_venv
echo ERROR: The build environment could not be created: %VENV%
set "RC=11" & goto :end
:err_pyver
echo ERROR: The build environment does not use 64-bit Python 3.14 with tkinter.
echo Fix: run clean.bat /all and start build.bat again.
set "RC=12" & goto :end
:err_pip
echo ERROR: Packages could not be installed or loaded - check the internet connection.
set "RC=13" & goto :end
:err_missing
echo ERROR: Missing in the project folder: %MISSING%
set "RC=14" & goto :end
:err_syntax
echo ERROR: VOXA.py contains a syntax error.
set "RC=14" & goto :end
:err_pyi
echo ERROR: PyInstaller failed - see the messages above.
set "RC=15" & goto :end
:err_result
echo ERROR: Missing in the build: %MISSING%
set "RC=16" & goto :end
:err_start
echo ERROR: dist\Voxa\voxa-cli.exe does not start.
set "RC=17" & goto :end

:end
if defined PAUSE_AT_END pause
exit /b %RC%

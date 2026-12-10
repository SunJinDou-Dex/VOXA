@echo off
rem ==========================================================================
rem  VOXA - remove build output
rem  Removes ONLY: build\  dist\  Release\  Installer\  __pycache__\ (project folder)
rem  With /all also the build environment .venv-build\
rem  Source code, voices, settings, cache and the development environment .venv
rem  are NOT touched.
rem ==========================================================================
setlocal EnableExtensions
cd /d "%~dp0"
if not exist "%~dp0pyinstaller.spec" (
    echo ERROR: clean.bat must be in the VOXA project folder - cancelled.
    exit /b 2
)
if not exist "%~dp0VOXA.py" (
    echo ERROR: VOXA.py not found - cancelled.
    exit /b 2
)
set "RC=0"
for %%D in ("build" "dist" "Release" "Installer" "__pycache__") do (
    if exist "%~dp0%%~D\" (
        echo Removing %%~D\
        rmdir /s /q "%~dp0%%~D"
        if exist "%~dp0%%~D\" (
            echo ERROR: %%~D\ could not be removed - is Voxa still running?
            set "RC=1"
        )
    )
)
if /i "%~1"=="/all" (
    if exist "%~dp0.venv-build\" (
        echo Removing .venv-build\
        rmdir /s /q "%~dp0.venv-build"
    )
)
if "%RC%"=="0" echo Done.
exit /b %RC%

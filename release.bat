@echo off
rem ==========================================================================
rem  VOXA - create a release
rem    1. build.bat (build the application)
rem    2. move dist\Voxa to Release\ (release structure)
rem    3. quick test of the finished application
rem    4. voice packs for the website (Installer\VoicePacks\v1\, tools\voice_packs.py)
rem    5. installer texts in 14 languages (tools\installer_texts.py)
rem    6. web installer with Inno Setup 7 (installer.iss): program without voices,
rem       setup downloads the voices from sunjindou.de; with /offline also the full installer
rem  Usage:   release.bat [/nobuild] [/offline] [/nopause]
rem  Exit codes: 1-17 as build.bat  20 release folder  21 quick test  22 voice packs
rem              23 installer texts  30 Inno Setup missing (Release\ is ready anyway)
rem              31 installer error
rem ==========================================================================
setlocal EnableExtensions
rem remember the project folder before SHIFT moves the parameters (including %%0)
set "ROOT=%~dp0"
set "PAUSE_AT_END=1"
set "BUILD=1"
set "OFFLINE="
:args
if "%~1"=="" goto :argsok
if /i "%~1"=="/nopause" set "PAUSE_AT_END="
if /i "%~1"=="/nobuild" set "BUILD="
if /i "%~1"=="/offline" set "OFFLINE=1"
shift
goto :args
:argsok
cd /d "%ROOT%"
echo ==============================================
echo   VOXA - release
echo ==============================================

if not defined BUILD goto :afterbuild
call "%ROOT%build.bat" /nopause
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
    echo ERROR: build failed - release cancelled.
    goto :end
)
:afterbuild
if not exist "%ROOT%dist\Voxa\Voxa.exe" (
    echo ERROR: dist\Voxa\Voxa.exe is missing - run build.bat first.
    set "RC=20" & goto :end
)

rem --- release structure: dist\Voxa becomes Release\ (same drive: fast, no copy) ---
if exist "%ROOT%Release\" rmdir /s /q "%ROOT%Release"
if exist "%ROOT%Release\" (
    echo ERROR: Release\ is locked - is Voxa still running?
    set "RC=20" & goto :end
)
move "%ROOT%dist\Voxa" "%ROOT%Release" >nul
if errorlevel 1 (
    echo ERROR: dist\Voxa could not be moved to Release.
    set "RC=20" & goto :end
)
echo Release folder: %ROOT%Release

rem --- quick test ---
"%ROOT%Release\voxa-cli.exe" --version
if errorlevel 1 (
    echo ERROR: Release\voxa-cli.exe does not start.
    set "RC=21" & goto :end
)
echo Note: full test with  Release\voxa-cli.exe --selftest full

rem --- Python for the helper scripts: build environment, else the Python launcher ---
set "PYEXE=%ROOT%.venv-build\Scripts\python.exe"
if not exist "%PYEXE%" (
    set "PYEXE="
    for /f "delims=" %%I in ('where py 2^>nul') do if not defined PYEXE set "PYEXE=%%I"
)

rem --- voice packs for the web installer ---
echo Creating voice packs ...
"%PYEXE%" "%ROOT%tools\voice_packs.py" "%ROOT%Release\voices" "%ROOT%Installer\VoicePacks" "%ROOT%build\voice_packs.iss"
if errorlevel 1 (
    echo ERROR: the voice packs could not be created.
    set "RC=22" & goto :end
)

rem --- installer texts (14 languages) and licence pages ---
"%PYEXE%" "%ROOT%tools\installer_texts.py" "%ROOT%."
if errorlevel 1 (
    echo ERROR: the installer texts could not be created.
    set "RC=23" & goto :end
)

rem --- find Inno Setup 7 ---
set "ISCC="
for %%P in ("%ProgramFiles%\Inno Setup 7\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe") do (
    if not defined ISCC if exist "%%~P" set "ISCC=%%~P"
)
if not defined ISCC (
    for /f "delims=" %%I in ('where iscc 2^>nul') do if not defined ISCC set "ISCC=%%I"
)
if not defined ISCC (
    echo.
    echo NOTE: Inno Setup 7 was not found - no installer is created.
    echo Install it: https://jrsoftware.org/isdl.php  or  winget install --id JRSoftware.InnoSetup.7 -e
    echo Then:       release.bat /nobuild
    set "RC=30" & goto :end
)
echo Inno Setup: %ISCC%
if not exist "%ROOT%Installer\" mkdir "%ROOT%Installer"
"%ISCC%" "%ROOT%installer.iss"
if errorlevel 1 (
    echo ERROR: Inno Setup could not create the web installer.
    set "RC=31" & goto :end
)
if not defined OFFLINE goto :done
"%ISCC%" /DOFFLINE "%ROOT%installer.iss"
if errorlevel 1 (
    echo ERROR: Inno Setup could not create the offline installer.
    set "RC=31" & goto :end
)
:done
echo.
echo Release ready:
echo   Application:   %ROOT%Release\
echo   Installer:     %ROOT%Installer\
dir /b "%ROOT%Installer\*.exe"
echo   Voice packs:   %ROOT%Installer\VoicePacks\v1\
echo   These packs must be on the website under /voxa/voices/v1/,
echo   otherwise the web installer cannot download any offline voices.
set "RC=0"

:end
if defined PAUSE_AT_END pause
exit /b %RC%

@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Build PrismPractice.exe

rem Builds PrismPractice.exe (the startup window) from launcher.py. Needed once per launcher change.
rem The build uses its own .venv-build so that the program's .venv stays untouched.

set "BUILD_PY=%~dp0.venv-build\Scripts\python.exe"
if exist "%BUILD_PY%" goto install
echo Creating the build environment in .venv-build...
py -3.12 -m venv "%~dp0.venv-build" 2>nul
if exist "%BUILD_PY%" goto install
py -3.13 -m venv "%~dp0.venv-build" 2>nul
if exist "%BUILD_PY%" goto install
echo Python 3.12 or 3.13 is required to build PrismPractice.exe.
goto failed

:install
"%BUILD_PY%" -m pip install -r requirements-launcher.txt
if errorlevel 1 goto failed
tasklist /fi "imagename eq PrismPractice.exe" | find /i "PrismPractice.exe" >nul && (
  echo Close Prism Practice before building: PrismPractice.exe is running.
  goto failed
)
"%BUILD_PY%" -m PyInstaller --noconfirm --clean --onefile --noconsole --name PrismPractice --icon "%~dp0launcher.ico" --version-file "%~dp0version_info.txt" --exclude-module tkinter --distpath "%~dp0." --workpath "%~dp0build\work" --specpath "%~dp0build" "%~dp0launcher.py"
if errorlevel 1 goto failed
echo.
echo Done: PrismPractice.exe is now in this folder.
pause
exit /b 0

:failed
echo.
echo Build failed. See the messages above.
pause
exit /b 1

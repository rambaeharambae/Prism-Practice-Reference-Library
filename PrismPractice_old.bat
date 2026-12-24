@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
set "VENV_PY=%~dp0.venv\Scripts\python.exe"

if exist "%VENV_PY%" goto check_requirements

echo Creating a local Python environment in .venv...
set "PY_LAUNCH="
py -3.12 --version >nul 2>nul
if not errorlevel 1 set "PY_LAUNCH=py -3.12"
if defined PY_LAUNCH goto create_venv
py -3.14 --version >nul 2>nul
if not errorlevel 1 set "PY_LAUNCH=py -3.14"
if defined PY_LAUNCH goto create_venv
py -3.13 --version >nul 2>nul
if not errorlevel 1 set "PY_LAUNCH=py -3.13"
if defined PY_LAUNCH goto create_venv
where python >nul 2>nul
if errorlevel 1 goto no_python
python -c "import sys; raise SystemExit(0 if (3,12) <= sys.version_info[:2] <= (3,14) else 1)" >nul 2>nul
if errorlevel 1 goto no_python
set "PY_LAUNCH=python"

:create_venv
%PY_LAUNCH% -m venv "%~dp0.venv"
if errorlevel 1 goto venv_failed
if not exist "%VENV_PY%" goto venv_failed

echo.
echo Prism Practice will use its own Python environment: .venv

:check_requirements
"%VENV_PY%" -c "import pdfplumber, pypdfium2, PIL, numpy, requests" >nul 2>nul
if errorlevel 1 goto install_requirements
goto run

:install_requirements
echo Installing Prism Practice dependencies into the local .venv...
"%VENV_PY%" -m pip install --upgrade pip
if errorlevel 1 goto install_failed
"%VENV_PY%" -m pip install -r requirements.txt
if errorlevel 1 goto install_failed

goto run

:run
"%VENV_PY%" app.py
if errorlevel 1 pause
exit /b %errorlevel%

:no_python
echo Python 3.12, 3.13 or 3.14 was not found. Install Python 3.12 and tick "Add Python to PATH".
pause
exit /b 1

:venv_failed
echo Could not create the local Python environment (.venv).
echo Check that Python is installed and that you have write access to this folder.
pause
exit /b 1

:install_failed
echo Dependency installation failed. Check the internet connection and the Python version.
pause
exit /b 1

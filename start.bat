@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"

set "PYTHON_EXE="
where py >nul 2>&1
if %errorlevel%==0 (
    py -3 -c "import sys" >nul 2>&1
    if !errorlevel!==0 set "PYTHON_EXE=py -3"
)
if not defined PYTHON_EXE (
    if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
        "%LOCALAPPDATA%\Python\bin\python.exe" -c "import sys" >nul 2>&1
        if !errorlevel!==0 set "PYTHON_EXE="%LOCALAPPDATA%\Python\bin\python.exe""
    )
)
if not defined PYTHON_EXE (
    where python >nul 2>&1
    if !errorlevel!==0 (
        python -c "import sys" >nul 2>&1
        if !errorlevel!==0 set "PYTHON_EXE=python"
    )
)

if not defined PYTHON_EXE (
    echo [ERROR] Python 3.11+ not found. Run setup.bat first.
    exit /b 1
)

%PYTHON_EXE% "%~dp0scripts\start_cluster.py"
exit /b %errorlevel%

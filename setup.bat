@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"
echo ============================================================
echo   NeuralMesh - Setup and Dependency Verification
echo ============================================================

set "PYTHON_EXE="
where py >nul 2>&1
if %errorlevel%==0 (
    py -3 -c "import sys; print(sys.executable)" >nul 2>&1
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
        python -c "import sys; assert sys.version_info >= (3, 11)" >nul 2>&1
        if !errorlevel!==0 set "PYTHON_EXE=python"
    )
)

if not defined PYTHON_EXE (
    echo [ERROR] Python 3.11+ was not found on this machine.
    echo Please install Python 3.11 or 3.12 from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during installation.
    exit /b 1
)

echo [1/5] Using Python: %PYTHON_EXE%
%PYTHON_EXE% --version

echo.
echo [2/5] Installing Python dependencies from requirements.txt ...
%PYTHON_EXE% -m pip install --upgrade pip
%PYTHON_EXE% -m pip install -r "%~dp0requirements.txt"
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install Python dependencies.
    exit /b 1
)

echo.
echo [3/5] Downloading and verifying local ONNX sentiment model ...
%PYTHON_EXE% "%~dp0scripts\download_model.py"
if %errorlevel% neq 0 (
    echo [ERROR] Model download or verification failed.
    exit /b 1
)

echo.
echo [4/5] Initializing SQLite database ...
%PYTHON_EXE% -c "import sys; sys.path.insert(0, r'%~dp0'); from backend.config import Settings; from backend.database import Database; db = Database(Settings().db_path); db.close(); print('[OK] Database initialized at', Settings().db_path)"
if %errorlevel% neq 0 (
    echo [ERROR] Database initialization failed.
    exit /b 1
)

echo.
echo [5/5] Checking Node.js and building React dashboard ...
where node >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Node.js not found. Install Node.js LTS from https://nodejs.org/
    exit /b 1
)
where npm >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] npm not found. Install Node.js LTS from https://nodejs.org/
    exit /b 1
)

pushd "%~dp0frontend"
call npm install
if %errorlevel% neq 0 (
    popd
    echo [ERROR] npm install failed.
    exit /b 1
)
call npm run build
if %errorlevel% neq 0 (
    popd
    echo [ERROR] Frontend production build failed.
    exit /b 1
)
popd

if not exist "%~dp0.env" (
    copy "%~dp0.env.example" "%~dp0.env" >nul
    echo [INFO] Created .env from .env.example
)

echo.
echo ============================================================
echo   [SUCCESS] NeuralMesh setup complete!
echo   Run start.bat to launch the coordinator, dashboard, and
echo   three independent local worker processes.
echo ============================================================
exit /b 0

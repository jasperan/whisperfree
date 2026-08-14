@echo off
REM Build the Whisper Free Windows executable (run from the repo root).
REM Requires Python 3.10+ on Windows.
setlocal

where python >nul 2>nul || (echo Python not found on PATH & exit /b 1)

echo [1/3] Creating virtual environment...
if not exist .venv (
    python -m venv .venv
)
call .venv\Scripts\activate.bat

echo [2/3] Installing dependencies...
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
if errorlevel 1 (echo Dependency install failed & exit /b 1)

echo [3/3] Building executable...
pyinstaller --noconfirm whisperfree.spec
if errorlevel 1 (echo Build failed & exit /b 1)

echo.
echo Done. Executable: dist\whisperfree.exe
echo Note: the first run downloads the Whisper model automatically.
endlocal

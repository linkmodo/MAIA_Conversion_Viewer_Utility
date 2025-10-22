@echo off
REM MAIA 3 to MAIA 2 Converter - Windows Batch Script
REM Quick launcher for the GUI application

echo.
echo ========================================
echo  MAIA 3 to MAIA 2 Converter
echo ========================================
echo.

REM Check if Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.8 or higher
    pause
    exit /b 1
)

REM Check if required packages are installed
python -c "import pydicom" >nul 2>&1
if errorlevel 1 (
    echo Installing required packages...
    pip install -r requirements.txt
    if errorlevel 1 (
        echo ERROR: Failed to install dependencies
        pause
        exit /b 1
    )
)

REM Launch GUI
echo Launching MAIA 3 Converter GUI...
echo.
python maia3_converter_gui.py

if errorlevel 1 (
    echo.
    echo ERROR: Application failed to start
    pause
)

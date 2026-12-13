@echo off
setlocal

set "VENV_DIR=%~dp0.venv"
set "REQUIREMENTS_FILE=%~dp0requirements.txt"

if not exist "%REQUIREMENTS_FILE%" (
    echo ERROR: Requirements file not found: "%REQUIREMENTS_FILE%"
    exit /b 1
)

if exist "%VENV_DIR%\Scripts\python.exe" goto install_dependencies

py -3 -c "import sys; sys.exit(sys.version_info.major != 3)" >nul 2>nul
if not errorlevel 1 (
    set "PYTHON_CMD=py -3"
    goto create_environment
)
python -c "import sys; sys.exit(sys.version_info.major != 3)" >nul 2>nul
if not errorlevel 1 (
    set "PYTHON_CMD=python"
    goto create_environment
)
if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
    "%LOCALAPPDATA%\Python\bin\python.exe" -c "import sys; sys.exit(sys.version_info.major != 3)" >nul 2>nul
    if not errorlevel 1 (
        set PYTHON_CMD="%LOCALAPPDATA%\Python\bin\python.exe"
        goto create_environment
    )
)
echo ERROR: A working Python 3 installation was not found. Install Python 3 with Tcl/Tk support and add it to PATH, then run this file again.
exit /b 1

:create_environment
echo Creating virtual environment in "%VENV_DIR%" ...
%PYTHON_CMD% -m venv "%VENV_DIR%"
if errorlevel 1 (
    echo ERROR: Failed to create the virtual environment.
    exit /b 1
)

:install_dependencies
"%VENV_DIR%\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
    echo ERROR: Failed to upgrade pip.
    exit /b 1
)

"%VENV_DIR%\Scripts\python.exe" -m pip install -r "%REQUIREMENTS_FILE%"
if errorlevel 1 (
    echo ERROR: Failed to install requirements.
    exit /b 1
)

"%VENV_DIR%\Scripts\python.exe" -c "import tkinter, numpy, matplotlib, sounddevice, scipy.io; from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg; print('Dependency check passed.')"
if errorlevel 1 (
    echo ERROR: Dependency check failed. Make sure your Python install includes Tcl/Tk and tkinter.
    exit /b 1
)

echo.
echo Python environment is ready.
echo To start the GUI, run:
echo   "%VENV_DIR%\Scripts\python.exe" "%~dp0studio.py"
echo.

endlocal

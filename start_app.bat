@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 goto :error_workdir

set "VENV_PYTHON=%~dp0.venv\Scripts\python.exe"

if exist "%VENV_PYTHON%" goto :install
if exist "%~dp0.venv" goto :error_broken_venv

echo [1/3] Creating Python virtual environment...

where py >nul 2>&1
if not errorlevel 1 (
    py -3.13 --version >nul 2>&1
    if not errorlevel 1 (
        py -3.13 -m venv "%~dp0.venv"
        if errorlevel 1 goto :error_venv
        goto :install
    )

    py --version >nul 2>&1
    if not errorlevel 1 (
        py -m venv "%~dp0.venv"
        if errorlevel 1 goto :error_venv
        goto :install
    )
)

where python >nul 2>&1
if errorlevel 1 goto :error_python

python -m venv "%~dp0.venv"
if errorlevel 1 goto :error_venv

:install
echo [2/3] Installing required packages...
"%VENV_PYTHON%" -m pip install --upgrade pip
if errorlevel 1 goto :error_install

"%VENV_PYTHON%" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 goto :error_install

echo [3/3] Starting Streamlit...
echo Close this window or press Ctrl+C to stop the app.
"%VENV_PYTHON%" -m streamlit run "%~dp0app.py"
if errorlevel 1 goto :error_streamlit
goto :end

:error_workdir
echo.
echo ERROR: Could not open the application folder.
goto :failed

:error_broken_venv
echo.
echo ERROR: The .venv folder exists but is incomplete.
echo Delete the .venv folder, then run start_app.bat again.
goto :failed

:error_python
echo.
echo ERROR: Python was not found.
echo Install Python with the Python Launcher and PATH enabled.
goto :failed

:error_venv
echo.
echo ERROR: Failed to create the virtual environment.
goto :failed

:error_install
echo.
echo ERROR: Failed to install required packages.
echo Check the internet connection and requirements.txt.
goto :failed

:error_streamlit
echo.
echo ERROR: Streamlit stopped with an error.
goto :failed

:failed
echo.
pause
exit /b 1

:end
endlocal
exit /b 0
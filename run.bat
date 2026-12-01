@echo off
cd /d "%~dp0"

where python >nul 2>nul
if not errorlevel 1 goto :run_py

where py >nul 2>nul
if not errorlevel 1 goto :run_pylauncher

echo [ERROR] Python not found.
echo Install it from: https://www.python.org/downloads/
goto :done

:run_py
python main.py
goto :done

:run_pylauncher
py main.py
goto :done

:done
echo.
pause

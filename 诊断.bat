@echo off
setlocal
cd /d "%~dp0"

rem Runs the GUI in a console window so any error message stays visible.
if not exist "python.exe" (
    echo.
    echo  [ERROR] python.exe not found. Please extract the whole archive again.
    echo.
    pause
    exit /b 1
)

python.exe gui.py
echo.
echo  ---- the program has exited ----
echo  If an error is shown above, send a screenshot of it.
pause

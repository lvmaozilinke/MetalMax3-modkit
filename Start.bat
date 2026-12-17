@echo off
chcp 65001 >nul
cd /d "%~dp0"
if defined MM3_PYTHON (
    "%MM3_PYTHON%" gui.py
) else (
    python gui.py
)
if errorlevel 1 pause

@echo off
chcp 65001 >nul
python gui.py
if errorlevel 1 pause

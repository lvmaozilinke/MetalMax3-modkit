@echo off
chcp 65001 >nul
setlocal DisableDelayedExpansion
if "%~1"=="" goto Usage
where py >nul 2>nul
if errorlevel 1 goto Python
py -3 -B "%~dp0install_mm3_patch.py" "%~f1" --output "%~dpn1_图鉴与调查.nds"
set "MM3_PATCH_RC=%errorlevel%"
goto Done
:Python
where python >nul 2>nul
if errorlevel 1 goto MissingPython
python -B "%~dp0install_mm3_patch.py" "%~f1" --output "%~dpn1_图鉴与调查.nds"
set "MM3_PATCH_RC=%errorlevel%"
goto Done
:Usage
echo 请将未安装图鉴的三代汉化 .nds 文件拖到本脚本上。
echo 也可以在终端运行：python -B install_mm3_patch.py 原版.nds --check
set "MM3_PATCH_RC=2"
goto Done
:MissingPython
echo 请先安装 Python 3.8 或更新版本。补丁依赖已包含在此文件夹内。
set "MM3_PATCH_RC=2"
:Done
echo.
if "%MM3_PATCH_RC%"=="0" echo 已完成。输出路径和 SHA-256 见上方，详细记录在同名 .nds.patch.json。
if not "%MM3_PATCH_RC%"=="0" echo 请查看上方停止原因；若输出已存在，可在终端指定另一个输出文件名。
pause
exit /b %MM3_PATCH_RC%

@echo off
chcp 65001 >nul
set "CAMPUS_PYTHON=%~dp0..\.venv\Scripts\python.exe"
if exist "%CAMPUS_PYTHON%" exit /b 0
echo 未找到项目专用环境，请先运行 setup.cmd。
exit /b 1

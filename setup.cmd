@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.lock.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -e . --no-deps
if errorlevel 1 goto failed
".venv\Scripts\python.exe" scripts\make_config.py
echo 环境已准备。下一步填写本地配置并运行 initialize.cmd。
pause
exit /b 0
:failed
echo 安装没有完成，请保留错误提示以便排查。
pause
exit /b 1

@echo off
chcp 65001 >nul
cd /d "%~dp0"
call scripts\python_path.cmd
if errorlevel 1 goto finished
"%CAMPUS_PYTHON%" -X utf8 scripts\run_demo.py
:finished
pause

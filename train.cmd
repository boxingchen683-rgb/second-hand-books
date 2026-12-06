@echo off
chcp 65001 >nul
cd /d "%~dp0"
call scripts\python_path.cmd
if errorlevel 1 goto end
"%CAMPUS_PYTHON%" -X utf8 manage.py train
:end
pause

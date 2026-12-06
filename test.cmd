@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "work\pytest-temp" mkdir "work\pytest-temp"
set "TMP=%~dp0work\pytest-temp"
set "TEMP=%~dp0work\pytest-temp"
call scripts\python_path.cmd
if errorlevel 1 goto end
"%CAMPUS_PYTHON%" -X utf8 -m pytest -p no:cacheprovider
:end
pause

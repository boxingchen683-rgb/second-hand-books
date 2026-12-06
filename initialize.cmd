@echo off
chcp 65001 >nul
cd /d "%~dp0"
call scripts\python_path.cmd
if errorlevel 1 goto end
"%CAMPUS_PYTHON%" -X utf8 manage.py init-db
if errorlevel 1 goto end
echo.
echo 数据库准备完成。接下来建立自己的管理员账号。
"%CAMPUS_PYTHON%" -X utf8 manage.py create-admin
:end
pause

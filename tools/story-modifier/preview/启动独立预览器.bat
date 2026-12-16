@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   Destiny Child ML Story ^& Staging Preview Studio
echo   Read-only sandbox preview (zero impact on live game)
echo ============================================================
set "PY=python"
if exist "D:\code\software\conda\python.exe" (
  set "PY=D:\code\software\conda\python.exe"
  set "PATH=D:\code\software\conda;D:\code\software\conda\Library\bin;D:\code\software\conda\Scripts;%PATH%"
)
"%PY%" "%~dp0preview_server.py" --port 8765
echo.
pause

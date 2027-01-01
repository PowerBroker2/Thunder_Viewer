@echo off
setlocal
powershell -NoProfile -File "%~dp0build-windows.ps1" %*
exit /b %errorlevel%

@echo off
setlocal
title Thunder Viewer
set "viewer_python=%~dp0..\.venv\Scripts\python.exe"
if not exist "%viewer_python%" set "viewer_python=python"
"%viewer_python%" "%~dp0Thunder_Viewer.py"
exit /b %errorlevel%

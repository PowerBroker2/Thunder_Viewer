@echo off
setlocal
set "viewer_python=%~dp0..\.venv\Scripts\python.exe"
if not exist "%viewer_python%" (
    python -m venv "%~dp0..\.venv"
    if errorlevel 1 exit /b 1
)
"%viewer_python%" -m pip install -r "%~dp0requirements.txt"
exit /b %errorlevel%

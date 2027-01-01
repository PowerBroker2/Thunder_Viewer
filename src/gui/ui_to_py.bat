@echo off
setlocal
pyside6-uic "%~dp0remotePlayGui.ui" -o "%~dp0remotePlayGui.py"
if errorlevel 1 exit /b 1
pyside6-uic "%~dp0usbFieldsGui.ui" -o "%~dp0usbFieldsGui.py"
rem overlay.py is maintained by hand to preserve its draggable widgets.

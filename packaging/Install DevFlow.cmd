@echo off
rem Double-click this file to install or update DevFlow.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
set CODE=%ERRORLEVEL%
echo.
if not defined DEVFLOW_NO_PAUSE pause
exit /b %CODE%

@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -NoExit -File ".\nisdas-users.ps1"
if errorlevel 1 (
  echo.
  echo The PowerShell script failed. Error level: %errorlevel%
  pause
)

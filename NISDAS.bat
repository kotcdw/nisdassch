@echo off
rem NISDAS SMS - setup and maintenance.
rem Double-click to run. Right-click and choose "Run as administrator"
rem for the two repair tasks.
title NISDAS SMS - setup
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0nisdas.ps1"
if errorlevel 1 (
  echo.
  echo The script stopped with an error. The message is above.
  pause
)

@echo off
rem One click: starts Django and the web interface, waits until both answer,
rem then opens the browser. Used by the "start when I sign in" option too.
title NISDAS SMS - starting
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0nisdas.ps1" -Start
